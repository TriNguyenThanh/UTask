"""Browser-side helpers shared by the T5 quality tests (responsive layout, accessibility, stability).

Everything here runs inside the page through Playwright; nothing talks to the backend.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, NamedTuple

from playwright.sync_api import Page, expect

WEB_DIR = Path(__file__).resolve().parents[2] / "apps" / "web"
AXE_SOURCE = WEB_DIR / "node_modules" / "axe-core" / "axe.min.js"
FINDINGS_DIR = Path(__file__).resolve().parents[1] / "reports" / "e2e"

MOBILE = {"width": 390, "height": 844}
TABLET = {"width": 768, "height": 1024}
DESKTOP = {"width": 1440, "height": 900}
# (viewport, test id) pairs for `@pytest.mark.parametrize("page", ..., indirect=True)`.
VIEWPORTS = [(MOBILE, "mobile-390x844"), (TABLET, "tablet-768x1024"), (DESKTOP, "desktop-1440x900")]


class Screen(NamedTuple):
    key: str
    route: str
    role: str
    name: str | re.Pattern[str]

    def open(self, page: Page, base_url: str) -> None:
        url = f"{base_url}{self.route}"
        page.goto(url)
        expect(page).to_have_url(url)
        expect(page.get_by_role(self.role, name=self.name, exact=True).first).to_be_visible()


def student_screens(project_id: str, class_id: str, issue_code: str) -> list[Screen]:
    project = f"/projects/{project_id}"
    return [
        Screen("my-work", "/my-work", "tablist", "Phạm vi thời gian nhiệm vụ"),
        Screen("courses", "/courses", "heading", "Môn học của bạn"),
        Screen(
            "course-team",
            f"/courses/{class_id}/team",
            "heading",
            re.compile(r"^Môn quản lý dự án \("),
        ),
        Screen("projects", "/projects", "tab", "Đang hoạt động"),
        Screen("board", f"{project}/board", "heading", re.compile(r"^To Do$", re.I)),
        Screen("backlog", f"{project}/backlog", "searchbox", "Tìm kiếm issue"),
        Screen("info", f"{project}/info", "region", "Bảng điều khiển dự án"),
        Screen("settings", f"{project}/settings", "heading", "Nhãn"),
        Screen(
            "issue-panel",
            f"{project}/board?issue={issue_code}",
            "dialog",
            f"Chi tiết issue {issue_code}",
        ),
        Screen("notifications", "/notifications", "tab", re.compile(r"^Tất cả")),
        Screen("profile", "/settings/profile", "heading", "Thông tin tài khoản"),
        Screen("security", "/settings/security", "heading", "Đổi mật khẩu"),
    ]


# Measures layout problems a user would see: the page scrolling sideways, and actionable controls that are
# cut off by the viewport edge. Controls inside an intentionally horizontally scrollable region (the Kanban
# board, tables) are exempt because the user can scroll to them.
LAYOUT_PROBE = """
() => {
  const vw = window.innerWidth;
  const scrollsX = (el) => {
    for (let node = el.parentElement; node && node !== document.body; node = node.parentElement) {
      const overflowX = getComputedStyle(node).overflowX;
      if ((overflowX === 'auto' || overflowX === 'scroll') && node.scrollWidth > node.clientWidth + 1) return true;
    }
    return false;
  };
  const visible = (el) => {
    const rect = el.getBoundingClientRect();
    const style = getComputedStyle(el);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none';
  };
  const cut = [];
  for (const el of document.querySelectorAll('main a[href], main button, main input, main select, main textarea, header button, header a')) {
    if (!visible(el) || scrollsX(el) || el.closest('[aria-hidden="true"]')) continue;
    const rect = el.getBoundingClientRect();
    if (rect.right > vw + 1 || rect.left < -1) {
      cut.push((el.getAttribute('aria-label') || el.innerText || el.tagName).trim().slice(0, 40) + ' @' + Math.round(rect.left) + '..' + Math.round(rect.right));
    }
  }
  return {
    viewport: vw,
    documentWidth: document.documentElement.scrollWidth,
    scrollsSideways: document.documentElement.scrollWidth > vw + 1,
    cut,
  };
}
"""


def layout_problems(page: Page) -> list[str]:
    """Human-readable layout problems on the current screen (empty list = usable)."""
    probe: dict[str, Any] = page.evaluate(LAYOUT_PROBE)
    problems = []
    if probe["scrollsSideways"]:
        problems.append(f"trang cuộn ngang ({probe['documentWidth']}px > {probe['viewport']}px)")
    problems.extend(f"điều khiển bị cắt: {item}" for item in probe["cut"])
    return problems


def run_axe(page: Page, rules: list[str] | None = None) -> list[dict[str, Any]]:
    """Run axe-core (the copy shipped in apps/web/node_modules) on the current page; returns its violations.

    `rules` restricts the run to the named rule ids; `None` runs every WCAG 2.x A/AA rule.
    """
    if not AXE_SOURCE.is_file():
        raise FileNotFoundError(f"axe-core not found at {AXE_SOURCE}")
    if not page.evaluate("typeof window.axe !== 'undefined'"):
        page.add_script_tag(path=str(AXE_SOURCE))
    options: dict[str, Any] = (
        {"runOnly": {"type": "rule", "values": rules}}
        if rules
        else {"runOnly": {"type": "tag", "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]}}
    )
    result = page.evaluate("(options) => window.axe.run(document, options)", options)
    return [
        {
            "rule": item["id"],
            "impact": item.get("impact"),
            "help": item["help"],
            "nodes": [node["target"] for node in item["nodes"]][:5],
            "count": len(item["nodes"]),
        }
        for item in result["violations"]
    ]


def record_findings(name: str, findings: Any) -> Path:
    """Persist raw audit findings as evidence next to the E2E report (not an assertion)."""
    FINDINGS_DIR.mkdir(parents=True, exist_ok=True)
    target = FINDINGS_DIR / f"{name}.json"
    target.write_text(json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
