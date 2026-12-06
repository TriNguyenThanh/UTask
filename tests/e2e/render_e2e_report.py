"""Scrub E2E fixture secrets and render a Vietnamese HTML summary report."""

from __future__ import annotations

import argparse
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

REDACTED = "[REDACTED]"
JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")
PASSWORD_PATTERN = re.compile(r"Utk![0-9a-fA-F]{16}aA9")


def scrub_fixtures_file(path: Path) -> None:
    """Clear sensitive password field from the E2E runtime fixture JSON."""
    if not path.is_file():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "password" in data:
        data["password"] = ""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scrub_text_file(path: Path) -> None:
    """Mask any accidental token or runtime password occurrences in a text/XML file."""
    if not path.is_file():
        return
    raw = path.read_text(encoding="utf-8", errors="replace")
    cleaned = PASSWORD_PATTERN.sub(REDACTED, JWT_PATTERN.sub(REDACTED, raw))
    if cleaned != raw:
        path.write_text(cleaned, encoding="utf-8")


def _parse_testcase(tc: ET.Element) -> dict:
    """Extract name, status, duration, and note from one JUnit `<testcase>` element."""
    """Extract name, case id, status, duration, and note from one JUnit `<testcase>`."""
    name = tc.attrib.get("name", "")
    duration = round(float(tc.attrib.get("time", "0") or 0), 2)
    failure_el = tc.find("failure")
    error_el = tc.find("error")
    skipped_el = tc.find("skipped")
    props = {
        p.attrib.get("name", ""): p.attrib.get("value", "") for p in tc.iterfind("properties/property")
    }

    if failure_el is not None or error_el is not None:
        err = failure_el if failure_el is not None else error_el
        status = "FAIL"
        note = (err.attrib.get("message") or err.text or "")[:300]
    elif skipped_el is not None:
        note = skipped_el.attrib.get("message", "")
        if skipped_el.attrib.get("type") == "pytest.xfail":
            status = "XFAIL"
        elif note.startswith("ENVIRONMENT BLOCKED:"):
            status = "BLOCKED"
        else:
            status = "SKIP"
    else:
        status = "PASS"
        note = "Đạt kỳ vọng trên trình duyệt đã chạy"

    return {"name": name, "status": status, "duration": duration, "note": note}
    return {
        "name": name,
        "case_id": props.get("case_id", ""),
        "status": status,
        "duration": duration,
        "note": note,
    }


def parse_junit(junit_path: Path) -> tuple[dict, list[dict]]:
    """Extract suite totals and individual test case outcomes from pytest JUnit XML."""
    tree = ET.parse(junit_path)
    root = tree.getroot()
    suite = root.find("testsuite") if root.tag == "testsuites" else root
    if suite is None:
        return {"tests": 0, "passed": 0, "xfail": 0, "failed": 0, "time": 0.0}, []
        return {
            "tests": 0,
            "definitions": 0,
            "passed": 0,
            "xfail": 0,
            "failed": 0,
            "blocked": 0,
            "skipped": 0,
            "time": 0.0,
        }, []

    cases = [_parse_testcase(tc) for tc in suite.findall("testcase")]
    summary = {
        "tests": len(cases),
        "definitions": len({
            (tc.get("classname", ""), tc.get("name", "").split("[", 1)[0])
            for tc in suite.findall("testcase")
        }),
        "passed": sum(1 for c in cases if c["status"] == "PASS"),
        "xfail": sum(1 for c in cases if c["status"] == "XFAIL"),
        "failed": sum(1 for c in cases if c["status"] == "FAIL"),
        "blocked": sum(1 for c in cases if c["status"] == "BLOCKED"),
        "skipped": sum(1 for c in cases if c["status"] == "SKIP"),
        "time": round(float(suite.attrib.get("time", "0") or 0), 2),
    }
    return summary, cases


def render_html(
    summary: dict, cases: list[dict], screenshot_dir: Path, *, min_mtime: float = 0.0
) -> str:
    """Render standalone Vietnamese E2E report HTML with clickable screenshot links."""
    screenshots = (
        [
            p
            for p in sorted(screenshot_dir.glob("*.png"))
            if p.stat().st_mtime >= min_mtime
            and not (summary["failed"] == 0 and p.name.startswith("failure_"))
        ]
        if screenshot_dir.is_dir()
        else []
    )
    generated_at = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    if summary["failed"]:
        overall_label, overall_badge = "CÓ LƯỢT KHÔNG ĐẠT", "badge-fail"
    elif summary["blocked"] or summary["skipped"] or summary["xfail"]:
        overall_label, overall_badge = "CHƯA XÁC MINH ĐỦ", "badge-blocked"
    else:
        overall_label, overall_badge = "ĐẠT", "badge-pass"

    case_rows = "\n".join(
        f"<tr>"
        f"<td class='mono'>{html.escape(c['name'])}</td>"
        f"<td class='mono'>{html.escape(c['case_id'])}</td>"
        f"<td class='num'>{c['duration']} s</td>"
        f"<td><span class='badge badge-{c['status'].lower()}'>{html.escape(c['status'])}</span></td>"
        f"<td>{html.escape(c['note'])}</td>"
        f"</tr>"
        for c in cases
    )

    shot_cards = "\n".join(
        f"<figure>"
        f"<figcaption>{html.escape(p.name)}</figcaption>"
        f"<img src='screenshots/{html.escape(p.name)}' alt='{html.escape(p.name)}' />"
        f"</figure>"
        for p in screenshots
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>Báo cáo Kiểm thử UI / E2E Playwright — UTask BTL</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2937; background: #f8fafc; }}
    h1, h2 {{ color: #0f3a60; margin-bottom: 8px; }}
    .meta {{ color: #475569; margin-bottom: 20px; font-size: 14px; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-bottom: 24px; }}
    .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; }}
    .card .label {{ font-size: 12px; color: #64748b; text-transform: uppercase; }}
    .card .value {{ font-size: 24px; font-weight: 700; margin-top: 4px; color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; margin-bottom: 24px; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; vertical-align: top; }}
    th {{ background: #1f4e78; color: #fff; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .mono {{ font-family: Consolas, monospace; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 600; font-size: 12px; }}
    .badge-pass {{ background: #dcfce7; color: #166534; }}
    .badge-xfail {{ background: #fef3c7; color: #92400e; }}
    .badge-fail {{ background: #fee2e2; color: #991b1b; }}
    .badge-blocked, .badge-skip {{ background: #fef3c7; color: #92400e; }}
    .shots {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 16px; }}
    figure {{ margin: 0; background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 10px; }}
    figcaption {{ font-size: 13px; font-weight: 600; margin-bottom: 8px; color: #0f3a60; }}
    img {{ width: 100%; height: auto; border: 1px solid #e2e8f0; border-radius: 4px; }}
  </style>
</head>
<body>
  <h1>Báo cáo Automation UI / E2E (Playwright + Page Object Model)</h1>
  <div class="meta">
    Trình duyệt: <strong>Chromium</strong>
    Trình duyệt: <strong>Playwright</strong> &bull; Môi trường: Vite và Docker cục bộ
    &bull; Thời điểm xuất: {html.escape(generated_at)}
    &bull; Trạng thái chạy: <span class="badge {"badge-pass" if overall_ok else "badge-fail"}">{"ĐẠT KẾ HOẠCH (phát hiện đúng BUG-01)" if overall_ok else "CÓ LỖI BẤT THƯỜNG"}</span>
    &bull; Trạng thái chạy: <span class="badge {overall_badge}">{overall_label}</span>
  </div>

  <div class="cards">
    <div class="card"><div class="label">Tổng lượt E2E</div><div class="value">{summary["tests"]}</div></div>
    <div class="card"><div class="label">Định nghĩa kiểm thử</div><div class="value">{summary["definitions"]}</div></div>
    <div class="card"><div class="label">Pass</div><div class="value">{summary["passed"]}</div></div>
    <div class="card"><div class="label">XFail (BUG-01)</div><div class="value">{summary["xfail"]}</div></div>
    <div class="card"><div class="label">XFail</div><div class="value">{summary["xfail"]}</div></div>
    <div class="card"><div class="label">Fail</div><div class="value">{summary["failed"]}</div></div>
    <div class="card"><div class="label">Bị chặn bởi môi trường</div><div class="value">{summary["blocked"]}</div></div>
    <div class="card"><div class="label">Bỏ qua khác</div><div class="value">{summary["skipped"]}</div></div>
    <div class="card"><div class="label">Tổng thời gian</div><div class="value">{summary["time"]} s</div></div>
  </div>

  <h2>1. Kết quả từng kịch bản E2E</h2>
  <table>
    <thead><tr><th>Test Case</th><th class="num">Thời gian</th><th>Trạng thái</th><th>Ghi chú</th></tr></thead>
    <thead><tr><th>Test Case</th><th>Mã kịch bản</th><th class="num">Thời gian</th><th>Trạng thái</th><th>Ghi chú</th></tr></thead>
    <tbody>{case_rows}</tbody>
  </table>

  <h2>2. Ảnh chụp minh chứng trình duyệt thật</h2>
  <div class="shots">{shot_cards or "<p>Chưa có ảnh chụp.</p>"}</div>
</body>
</html>
"""


def main() -> None:
    """Scrub secrets and render HTML summary from E2E JUnit XML."""
    parser = argparse.ArgumentParser(description="Render UTask E2E summary HTML.")
    parser.add_argument("--junit", type=Path, default=Path("tests/reports/e2e/e2e-junit.xml"))
    parser.add_argument("--html", type=Path, default=Path("tests/reports/e2e/e2e-summary.html"))
    parser.add_argument("--screenshots", type=Path, default=Path("tests/reports/e2e/screenshots"))
    parser.add_argument("--scrub-fixtures", type=Path, default=None)
    args = parser.parse_args()

    if args.scrub_fixtures:
        scrub_fixtures_file(args.scrub_fixtures)
    scrub_text_file(args.junit)

    summary, cases = parse_junit(args.junit)
    cutoff = args.junit.stat().st_mtime - float(summary["time"]) - 10.0
    args.html.parent.mkdir(parents=True, exist_ok=True)
    args.html.write_text(
        render_html(summary, cases, args.screenshots, min_mtime=cutoff),
        encoding="utf-8",
    )
    print(f"Generated E2E HTML report: {args.html}")


if __name__ == "__main__":
    main()
