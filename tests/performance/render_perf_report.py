"""Render Vietnamese HTML summary from 3 k6 Load runs + 1 Spike run."""

from __future__ import annotations

import argparse
import html
import json
from datetime import UTC, datetime
from pathlib import Path

BADGE_PASS = "badge-pass"
BADGE_FAIL = "badge-fail"


def _extract_metrics(summary_path: Path) -> dict[str, float]:
    """Extract normalized k6 summary metrics from `--summary-export` JSON."""
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = data.get("metrics", {})

    dur = metrics.get("http_req_duration", {}).get("values") or metrics.get("http_req_duration", {})
    reqs = metrics.get("http_reqs", {}).get("values") or metrics.get("http_reqs", {})
    failed = metrics.get("http_req_failed", {}).get("values") or metrics.get("http_req_failed", {})
    checks = metrics.get("checks", {}).get("values") or metrics.get("checks", {})

    fail_rate = failed.get("rate")
    if fail_rate is None:
        fail_rate = failed.get("value", 0.0)
    check_rate = checks.get("rate")
    if check_rate is None:
        check_rate = checks.get("value", 0.0)

    return {
        "requests": float(reqs.get("count", 0)),
        "rps": round(float(reqs.get("rate", 0.0)), 2),
        "avg_ms": round(float(dur.get("avg", 0.0)), 2),
        "med_ms": round(float(dur.get("med", 0.0)), 2),
        "p90_ms": round(float(dur.get("p(90)", 0.0)), 2),
        "p95_ms": round(float(dur.get("p(95)", 0.0)), 2),
        "max_ms": round(float(dur.get("max", 0.0)), 2),
        "error_pct": round(float(fail_rate) * 100.0, 3),
        "checks_pct": round(float(check_rate) * 100.0, 2),
    }


def _average_runs(runs: list[dict[str, float]]) -> dict[str, float]:
    """Compute arithmetic mean across multiple k6 summary runs."""
    if not runs:
        return {}
    keys = runs[0].keys()
    return {key: round(sum(run[key] for run in runs) / len(runs), 2) for key in keys}


def _wrap_strong(text: str, *, bold: bool) -> str:
    """Optionally wrap table cell text in `<strong>` tags."""
    return f"<strong>{text}</strong>" if bold else text


def _render_metric_row(
    label: str,
    metrics: dict[str, float],
    *,
    badge_ok: bool,
    ok_label: str,
    fail_label: str,
    bold: bool = False,
    row_class: str = "",
) -> str:
    """Render one Load, Load Average, or Spike performance table row."""
    req_val = round(metrics["requests"], 1) if bold else int(metrics["requests"])
    badge_cls = BADGE_PASS if badge_ok else BADGE_FAIL
    badge_text = ok_label if badge_ok else fail_label
    tr_attr = f" class='{row_class}'" if row_class else ""
    cells = [
        _wrap_strong(html.escape(label), bold=bold),
        _wrap_strong(str(req_val), bold=bold),
        _wrap_strong(f"{metrics['rps']} req/s", bold=bold),
        _wrap_strong(f"{metrics['avg_ms']} ms", bold=bold),
        _wrap_strong(f"{metrics['med_ms']} ms", bold=bold),
        f"<strong>{metrics['p95_ms']} ms</strong>",
        _wrap_strong(f"{metrics['max_ms']} ms", bold=bold),
        _wrap_strong(f"{metrics['error_pct']}%", bold=bold),
    ]
    td_html = f"<td>{cells[0]}</td>" + "".join(f"<td class='num'>{cell}</td>" for cell in cells[1:])
    return (
        f"<tr{tr_attr}>{td_html}<td><span class='badge {badge_cls}'>{badge_text}</span></td></tr>"
    )


def render_html(
    load_runs: list[tuple[str, dict[str, float]]],
    spike_run: tuple[str, dict[str, float]] | None,
    machine_info: dict,
    stress_run: tuple[str, dict[str, float]] | None = None,
) -> str:
    """Build standalone Vietnamese HTML report comparing Load/Spike runs against SLA."""
    load_avg = _average_runs([metrics for _, metrics in load_runs])
    load_sla_ok = bool(load_avg and load_avg["p95_ms"] < 500.0 and load_avg["error_pct"] < 1.0)
    generated_at = datetime.now(UTC).astimezone().strftime("%Y-%m-%d %H:%M:%S")

    rows = [
        _render_metric_row(
            label,
            m,
            badge_ok=m["p95_ms"] < 500.0 and m["error_pct"] < 1.0,
            ok_label="Đạt SLA",
            fail_label="Vượt ngưỡng",
        )
        for label, m in load_runs
    ]
    if load_avg:
        rows.append(
            _render_metric_row(
                "Trung bình 3 lần (Load 20 VU)",
                load_avg,
                badge_ok=load_sla_ok,
                ok_label="ĐẠT SLA (p95 < 500ms, Lỗi < 1%)",
                fail_label="CHƯA ĐẠT SLA",
                bold=True,
                row_class="avg",
            )
        )
    if spike_run:
        s_label, s = spike_run
        rows.append(
            _render_metric_row(
                s_label,
                s,
                badge_ok=s["p95_ms"] < 1500.0 and s["error_pct"] < 5.0,
                ok_label="Đạt Spike (< 1500ms, < 5%)",
                fail_label="Vượt ngưỡng",
            )
        )
    if stress_run:
        st_label, st = stress_run
        rows.append(
            _render_metric_row(
                st_label,
                st,
                badge_ok=st["p95_ms"] < 2000.0 and st["error_pct"] < 5.0,
                ok_label="Đạt Stress (< 2000ms, < 5%)",
                fail_label="Vượt ngưỡng",
            )
        )

    spike_metrics = spike_run[1] if spike_run else {}
    spike_p95 = spike_metrics.get("p95_ms", 0)
    spike_rps = spike_metrics.get("rps", 0)
    spike_err = spike_metrics.get("error_pct", 0)

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <title>Báo cáo Kiểm thử Hiệu năng k6 — UTask BTL</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2937; background: #f8fafc; }}
    h1, h2 {{ color: #0f3a60; margin-bottom: 8px; }}
    .meta {{ color: #475569; margin-bottom: 20px; font-size: 14px; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 24px; }}
    .card {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; }}
    .card .label {{ font-size: 12px; color: #64748b; text-transform: uppercase; }}
    .card .value {{ font-size: 22px; font-weight: 700; margin-top: 4px; color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; margin-bottom: 24px; font-size: 13px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
    th {{ background: #1f4e78; color: #fff; }}
    tr.avg {{ background: #e9edf4; }}
    .num {{ text-align: right; white-space: nowrap; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 600; font-size: 12px; }}
    .badge-pass {{ background: #dcfce7; color: #166534; }}
    .badge-fail {{ background: #fee2e2; color: #991b1b; }}
    .box {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; font-size: 13px; }}
  </style>
</head>
<body>
  <h1>Báo cáo Kiểm thử Hiệu năng (k6 Load &amp; Spike Test) — UTask BTL</h1>
  <div class="meta">
    Mục tiêu đo: <code>http://localhost:8080</code> (Docker Nginx + Core Service local)
    &bull; Thời điểm: {html.escape(generated_at)}
  </div>

  <div class="cards">
    <div class="card"><div class="label">Load TB 3 lần — p95</div><div class="value">{load_avg.get("p95_ms", 0)} ms</div></div>
    <div class="card"><div class="label">Load TB — Throughput</div><div class="value">{load_avg.get("rps", 0)} req/s</div></div>
    <div class="card"><div class="label">Load TB — Error %</div><div class="value">{load_avg.get("error_pct", 0)}%</div></div>
    <div class="card"><div class="label">Spike 60 VU — p95</div><div class="value">{spike_p95} ms</div></div>
    <div class="card"><div class="label">Spike 60 VU — Throughput</div><div class="value">{spike_rps} req/s</div></div>
    <div class="card"><div class="label">Spike 60 VU — Error %</div><div class="value">{spike_err}%</div></div>
  </div>

  <h2>1. Bảng kết quả từng lần chạy</h2>
  <table>
    <thead>
      <tr>
        <th>Kịch bản</th>
        <th class="num">Tổng Request</th>
        <th class="num">Throughput</th>
        <th class="num">Avg</th>
        <th class="num">Median</th>
        <th class="num">p95</th>
        <th class="num">Max</th>
        <th class="num">Error %</th>
        <th>Đánh giá</th>
      </tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>

  <h2>2. Cấu hình máy chạy thực nghiệm (Test Environment)</h2>
  <div class="box">
    <ul>
      <li><strong>CPU:</strong> {html.escape(str(machine_info.get("cpu", "N/A")))} ({html.escape(str(machine_info.get("cores", "N/A")))} logical cores)</li>
      <li><strong>RAM:</strong> {html.escape(str(machine_info.get("ram_gb", "N/A")))} GB</li>
      <li><strong>Hệ điều hành:</strong> {html.escape(str(machine_info.get("os", "Windows")))}</li>
      <li><strong>Công cụ đo:</strong> {html.escape(str(machine_info.get("k6_version", "k6")))}</li>
    </ul>
  </div>
</body>
</html>
"""


def main() -> None:
    """Parse k6 JSON exports and generate standalone Vietnamese HTML report."""
    parser = argparse.ArgumentParser(description="Render k6 HTML performance summary.")
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=Path("tests/reports/performance"),
    )
    args = parser.parse_args()

    load_runs: list[tuple[str, dict[str, float]]] = []
    for idx in (1, 2, 3):
        path = args.report_dir / f"load-run-{idx}.json"
        if path.is_file():
            load_runs.append((f"Load Test (20 VU) - Lần {idx}", _extract_metrics(path)))

    spike_path = args.report_dir / "spike-run.json"
    spike_run = (
        ("Spike Test (5 -> 60 -> 5 VU)", _extract_metrics(spike_path))
        if spike_path.is_file()
        else None
    )

    stress_path = args.report_dir / "stress-run.json"
    stress_run = (
        ("Stress Test (15 -> 35 -> 70 -> 0 VU)", _extract_metrics(stress_path))
        if stress_path.is_file()
        else None
    )

    machine_path = args.report_dir / "machine-info.json"
    machine_info = (
        json.loads(machine_path.read_text(encoding="utf-8")) if machine_path.is_file() else {}
    )

    out_html = args.report_dir / "k6-summary.html"
    out_html.write_text(
        render_html(load_runs, spike_run, machine_info, stress_run=stress_run),
        encoding="utf-8",
    )
    print(f"Generated k6 performance HTML report: {out_html}")


if __name__ == "__main__":
    main()
