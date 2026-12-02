"""Scrub sensitive tokens from Newman artifacts and render a Vietnamese HTML summary."""

from __future__ import annotations

import argparse
import html
import json
import math
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

REDACTED = "[REDACTED]"
BADGE_PASS = "badge-pass"
BADGE_FAIL = "badge-fail"
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
PASSWORD_PATTERN = re.compile(r"Utk![0-9a-fA-F]{16}aA9")
SENSITIVE_JSON_KEYS = frozenset({"password", "access", "refresh"})
SENSITIVE_HEADER_KEYS = frozenset({"authorization", "cookie", "set-cookie", "x-service-key"})


def _redact_text(text: str) -> str:
    """Mask JWT-like tokens and runtime fixture passwords in arbitrary text."""
    return PASSWORD_PATTERN.sub(REDACTED, JWT_PATTERN.sub(REDACTED, text))


def _scrub_json_payload(raw_text: str) -> str:
    """Redact sensitive JSON keys when a raw body or stream is valid JSON."""
    scrubbed = _redact_text(raw_text)
    try:
        parsed = json.loads(scrubbed)
    except ValueError:
        return scrubbed

    def _walk(node):
        if isinstance(node, dict):
            return {
                k: (REDACTED if k.lower() in SENSITIVE_JSON_KEYS else _walk(v))
                for k, v in node.items()
            }
        if isinstance(node, list):
            return [_walk(item) for item in node]
        return node

    return json.dumps(_walk(parsed), ensure_ascii=False)


def _scrub_headers(headers: list[dict] | None) -> None:
    """Mask sensitive HTTP header values in-place."""
    if not isinstance(headers, list):
        return
    for header in headers:
        if isinstance(header, dict) and str(header.get("key", "")).lower() in SENSITIVE_HEADER_KEYS:
            header["value"] = REDACTED


def _scrub_env_values(values: list[dict] | None) -> None:
    """Clear passwords and token values in a Postman variable list in-place."""
    if not isinstance(values, list):
        return
    for entry in values:
        if isinstance(entry, dict):
            key = str(entry.get("key", ""))
            if key == "password" or key.endswith("_token"):
                entry["value"] = ""


def scrub_newman_report(report: dict) -> dict:
    """Remove Bearer JWTs, refresh cookies, and passwords from a Newman JSON report."""
    for scope_key in ("environment", "globals"):
        scope = report.get(scope_key)
        if isinstance(scope, dict):
            _scrub_env_values(scope.get("values"))

    run = report.get("run", {})
    for execution in run.get("executions", []):
        req = execution.get("request") or {}
        _scrub_headers(req.get("header"))
        body = req.get("body")
        if isinstance(body, dict) and isinstance(body.get("raw"), str):
            body["raw"] = _scrub_json_payload(body["raw"])

        resp = execution.get("response") or {}
        _scrub_headers(resp.get("header"))
        stream = resp.get("stream")
        if isinstance(stream, dict) and isinstance(stream.get("data"), list):
            raw_bytes = bytes(int(b) & 0xFF for b in stream["data"])
            cleaned = _scrub_json_payload(raw_bytes.decode("utf-8", errors="replace")).encode(
                "utf-8"
            )
            stream["data"] = list(cleaned)
    return report


def scrub_environment_file(env_path: Path) -> None:
    """Reset runtime passwords and tokens in a generated Postman environment file."""
    if not env_path.is_file():
        return
    env_data = json.loads(env_path.read_text(encoding="utf-8"))
    _scrub_env_values(env_data.get("values"))
    env_path.write_text(json.dumps(env_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scrub_junit_file(junit_path: Path) -> None:
    """Mask any accidental token or password leaks in Newman JUnit XML output."""
    if not junit_path.is_file():
        return
    original = junit_path.read_text(encoding="utf-8", errors="replace")
    junit_path.write_text(_redact_text(original), encoding="utf-8")


def _extract_folder_map(collection: dict) -> dict[str, str]:
    """Map Postman request item IDs to their parent folder names."""
    mapping: dict[str, str] = {}

    def _visit(items: list[dict], folder_name: str) -> None:
        for item in items:
            if "item" in item:
                _visit(item["item"], item.get("name", folder_name))
            elif item.get("id"):
                mapping[item["id"]] = folder_name

    _visit(collection.get("item", []), "Gốc")
    return mapping


def _build_url_path(request_obj: dict) -> str:
    """Reconstruct readable relative URL path from Newman request descriptor."""
    url_obj = request_obj.get("url") or {}
    path_parts = [str(part) for part in url_obj.get("path", []) if part is not None]
    path = "/" + "/".join(path_parts)
    query_items = url_obj.get("query") or []
    query_pairs = [
        f"{item.get('key', '')}={item.get('value', '')}" for item in query_items if item.get("key")
    ]
    return f"{path}?{'&'.join(query_pairs)}" if query_pairs else path


def _percentile(sorted_values: list[float], pct: float) -> float:
    """Compute nearest-rank percentile on a non-empty ascending numeric list."""
    if not sorted_values:
        return 0.0
    index = max(
        0,
        min(len(sorted_values) - 1, math.ceil((pct / 100.0) * len(sorted_values)) - 1),
    )
    return float(sorted_values[index])


def _render_detail_row(row: dict) -> str:
    """Render one HTML table row without PEP 701 nested quotes for Python 3.11 compatibility."""
    badge_cls = BADGE_PASS if row["passed"] else BADGE_FAIL
    badge_label = "PASS" if row["passed"] else "FAIL"
    note = row["failure_note"]
    err_html = f"<div class='err'>{html.escape(note)}</div>" if note else ""
    asserts_text = f"{row['assert_passed']}/{row['assert_total']}"
    return (
        f"<tr>"
        f"<td class='num'>{row['index']}</td>"
        f"<td>{html.escape(row['folder'])}</td>"
        f"<td>{html.escape(row['name'])}</td>"
        f"<td><code>{html.escape(row['method'])}</code></td>"
        f"<td class='mono'>{html.escape(row['path'])}</td>"
        f"<td class='num'><code>{html.escape(str(row['status']))}</code></td>"
        f"<td class='num'>{row['latency']} ms</td>"
        f"<td class='num'>{asserts_text}</td>"
        f"<td><span class='badge {badge_cls}'>{badge_label}</span>{err_html}</td>"
        f"</tr>"
    )


def _render_folder_row(folder: str, info: dict[str, int]) -> str:
    """Render one folder-level summary row for the HTML report."""
    fail_count = info["failed"]
    fail_cls = "fail" if fail_count else ""
    badge_cls = BADGE_PASS if fail_count == 0 else BADGE_FAIL
    badge_text = "Đạt" if fail_count == 0 else "Lỗi"
    return (
        f"<tr>"
        f"<td>{html.escape(folder)}</td>"
        f"<td class='num'>{info['total']}</td>"
        f"<td class='num pass'>{info['passed']}</td>"
        f"<td class='num {fail_cls}'>{fail_count}</td>"
        f"<td><span class='badge {badge_cls}'>{badge_text}</span></td>"
        f"</tr>"
    )


def _parse_execution_row(
    idx: int, execution: dict, folder_map: dict[str, str]
) -> tuple[dict, int | None, float]:
    """Extract normalized request row metrics from a single Newman execution entry."""
    item = execution.get("item") or {}
    req = execution.get("request") or {}
    resp = execution.get("response") or {}
    assertions = execution.get("assertions") or []

    folder_name = folder_map.get(item.get("id", ""), "Khác")
    req_name = item.get("name", f"Request #{idx}")
    method = req.get("method", "GET")
    path = _build_url_path(req)
    status_code = resp.get("code")
    latency_ms = float(resp.get("responseTime") or 0)

    total_asserts = len(assertions)
    failed_asserts = [
        (a.get("assertion", ""), (a.get("error") or {}).get("message", ""))
        for a in assertions
        if a.get("error")
    ]
    passed = not execution.get("requestError") and not failed_asserts
    row = {
        "index": idx,
        "folder": folder_name,
        "name": req_name,
        "method": method,
        "path": path,
        "status": status_code if status_code is not None else "ERR",
        "latency": round(latency_ms, 1),
        "assert_passed": total_asserts - len(failed_asserts),
        "assert_total": total_asserts,
        "passed": passed,
        "failure_note": "; ".join(f"{name}: {msg}" for name, msg in failed_asserts),
    }
    return row, status_code if isinstance(status_code, int) else None, latency_ms


def _summarize_executions(
    executions: list[dict], folder_map: dict[str, str]
) -> tuple[list[dict], dict[str, dict[str, int]], list[float], dict[str, int], int]:
    """Aggregate Newman execution rows, folder pass/fail totals, and HTTP status counts."""
    rows: list[dict] = []
    folder_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "passed": 0, "failed": 0}
    )
    latencies: list[float] = []
    status_counts: dict[str, int] = defaultdict(int)
    server_errors = 0

    for idx, execution in enumerate(executions, start=1):
        row, status_code, latency_ms = _parse_execution_row(idx, execution, folder_map)
        rows.append(row)
        latencies.append(latency_ms)
        if status_code is not None:
            status_counts[str(status_code)] += 1
            if status_code >= 500:
                server_errors += 1

        bucket = folder_stats[row["folder"]]
        bucket["total"] += 1
        bucket["passed" if row["passed"] else "failed"] += 1

    return rows, folder_stats, latencies, status_counts, server_errors


def render_html(report: dict) -> str:
    """Render standalone Vietnamese HTML summary suitable for BTL appendix/screenshots."""
    collection = report.get("collection", {})
    folder_map = _extract_folder_map(collection)
    executions = report.get("run", {}).get("executions", [])
    stats = report.get("run", {}).get("stats", {})

    rows, folder_stats, latencies, status_counts, server_errors = _summarize_executions(
        executions, folder_map
    )

    sorted_lat = sorted(latencies)
    avg_ms = round(sum(sorted_lat) / len(sorted_lat), 1) if sorted_lat else 0.0
    p95_ms = round(_percentile(sorted_lat, 95.0), 1)
    max_ms = round(max(sorted_lat), 1) if sorted_lat else 0.0

    req_stats = stats.get("requests", {})
    assert_stats = stats.get("assertions", {})
    total_requests = req_stats.get("total", len(rows))
    failed_requests = req_stats.get("failed", sum(1 for row in rows if not row["passed"]))
    total_assertions = assert_stats.get("total", sum(row["assert_total"] for row in rows))
    failed_assertions = assert_stats.get(
        "failed", sum(row["assert_total"] - row["assert_passed"] for row in rows)
    )

    folder_rows_html = "\n".join(
        _render_folder_row(folder, info) for folder, info in folder_stats.items()
    )
    detail_rows_html = "\n".join(_render_detail_row(row) for row in rows)

    status_summary = ", ".join(
        f"HTTP {html.escape(code)}: {count}" for code, count in sorted(status_counts.items())
    )
    generated_at = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    overall_pass = failed_requests == 0 and failed_assertions == 0 and server_errors == 0
    overall_badge = BADGE_PASS if overall_pass else BADGE_FAIL
    overall_text = "ĐẠT (0 lỗi)" if overall_pass else "CÓ LỖI CẦN XEM XÉT"
    req_err_cls = "pass" if failed_requests == 0 else "fail"
    assert_err_cls = "pass" if failed_assertions == 0 else "fail"
    srv_err_cls = "pass" if server_errors == 0 else "fail"
    collection_name = html.escape(collection.get("info", {}).get("name", "UTask API"))
    status_display = status_summary or "Chưa có dữ liệu"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>Báo cáo Kiểm thử API UTask (Postman + Newman)</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2937; background: #f8fafc; }}
    h1, h2 {{ color: #0f3a60; margin-bottom: 8px; }}
    .meta {{ color: #475569; margin-bottom: 20px; font-size: 14px; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 24px; }}
    .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; }}
    .card .label {{ font-size: 12px; color: #64748b; text-transform: uppercase; }}
    .card .value {{ font-size: 24px; font-weight: 700; margin-top: 4px; color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; margin-bottom: 24px; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
    th {{ background: #1f4e78; color: #fff; position: sticky; top: 0; }}
    tr:nth-child(even) {{ background: #f8fafc; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .mono {{ font-family: Consolas, monospace; word-break: break-all; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 600; font-size: 12px; }}
    .badge-pass {{ background: #dcfce7; color: #166534; }}
    .badge-fail {{ background: #fee2e2; color: #991b1b; }}
    .pass {{ color: #166534; font-weight: 600; }}
    .fail {{ color: #991b1b; font-weight: 600; }}
    .err {{ color: #991b1b; font-size: 12px; margin-top: 4px; }}
  </style>
</head>
<body>
  <h1>Báo cáo Kiểm thử API Tự động — UTask BTL</h1>
  <div class="meta">
    Bộ collection: <strong>{collection_name}</strong>
    &bull; Gateway: <code>http://localhost:8080</code>
    &bull; Thời điểm xuất: {html.escape(generated_at)}
    &bull; Kết luận: <span class="badge {overall_badge}">{overall_text}</span>
  </div>

  <div class="cards">
    <div class="card"><div class="label">Tổng số Request</div><div class="value">{total_requests}</div></div>
    <div class="card"><div class="label">Request Lỗi</div><div class="value {req_err_cls}">{failed_requests}</div></div>
    <div class="card"><div class="label">Tổng Assertions</div><div class="value">{total_assertions}</div></div>
    <div class="card"><div class="label">Assertions Lỗi</div><div class="value {assert_err_cls}">{failed_assertions}</div></div>
    <div class="card"><div class="label">Lỗi Server (5xx)</div><div class="value {srv_err_cls}">{server_errors}</div></div>
    <div class="card"><div class="label">Độ trễ TB / p95 / Max</div><div class="value">{avg_ms} / {p95_ms} / {max_ms} ms</div></div>
  </div>

  <p class="meta">Phân bố mã HTTP thực tế: {status_display}</p>

  <h2>1. Tổng hợp theo nhóm chức năng (User Story / OWASP)</h2>
  <table>
    <thead><tr><th>Nhóm kiểm thử</th><th class="num">Số Request</th><th class="num">Đạt</th><th class="num">Lỗi</th><th>Trạng thái</th></tr></thead>
    <tbody>{folder_rows_html}</tbody>
  </table>

  <h2>2. Chi tiết từng Request &amp; Assertions</h2>
  <table>
    <thead>
      <tr>
        <th class="num">#</th>
        <th>Nhóm</th>
        <th>Tên ca kiểm thử</th>
        <th>Method</th>
        <th>Endpoint</th>
        <th class="num">HTTP</th>
        <th class="num">Thời gian</th>
        <th class="num">Assertions</th>
        <th>Kết quả</th>
      </tr>
    </thead>
    <tbody>{detail_rows_html}</tbody>
  </table>
</body>
</html>
"""


def main() -> None:
    """Scrub secrets from Newman outputs and generate HTML report."""
    parser = argparse.ArgumentParser(description="Render UTask Newman summary HTML.")
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("tests/reports/api/newman-report.json"),
        help="Path to Newman JSON report file.",
    )
    parser.add_argument(
        "--html",
        type=Path,
        default=Path("tests/reports/api/newman-summary.html"),
        help="Path to output Vietnamese HTML report.",
    )
    parser.add_argument(
        "--junit",
        type=Path,
        default=Path("tests/reports/api/newman-junit.xml"),
        help="Optional JUnit XML path to scrub for secrets.",
    )
    parser.add_argument(
        "--scrub-env",
        type=Path,
        default=None,
        help="Optional runtime Postman environment JSON path whose passwords/tokens should be cleared.",
    )
    args = parser.parse_args()

    report_data = json.loads(args.report.read_text(encoding="utf-8"))
    cleaned_report = scrub_newman_report(report_data)
    args.report.write_text(
        json.dumps(cleaned_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    if args.junit:
        scrub_junit_file(args.junit)
    if args.scrub_env:
        scrub_environment_file(args.scrub_env)

    args.html.parent.mkdir(parents=True, exist_ok=True)
    args.html.write_text(render_html(cleaned_report), encoding="utf-8")
    print(f"Generated clean HTML report: {args.html}")


if __name__ == "__main__":
    main()
