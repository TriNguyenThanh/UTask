"""Role and authorization checks in the browser against the real backend (T1).

What each account sees on direct URL access, session isolation and revoked sessions. The backend is real
(Docker); `ApiSession` only prepares state (for example an admin revoking a session).
Local Docker data only; `seed_authorization_fixtures.py` creates the actors with a random tag.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from backend_api_support import ApiSession, seed_authorization_fixtures
from pages import LoginPage
from playwright.sync_api import Page, expect

FORBIDDEN_TEXT = "Không đủ quyền truy cập"
NOT_FOUND_TEXT = "Không tìm thấy"
GENERIC_NOT_FOUND_TEXT = "Không tìm thấy trang"

expect.set_options(timeout=15_000)


@pytest.fixture(scope="module")
def authz() -> dict:
    return seed_authorization_fixtures()


def _email(authz: dict, key: str) -> str:
    return authz["users"][key]["email"]


def _api(authz: dict, key: str | None) -> ApiSession:
    return ApiSession() if key is None else ApiSession(_email(authz, key), authz["password"])


# ---------------------------------------------------------------- Browser matrix


def _login(page: Page, base: str, shots: Path, authz: dict, key: str) -> None:
    login = LoginPage(page, base, shots)
    login.open()
    login.login(_email(authz, key), authz["password"])
    # Student layout names the sidebar nav "Điều hướng chính"; teacher/admin layouts only name the sidebar.
    expect(page).not_to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
    expect(page.get_by_label("Điều hướng chính").first).to_be_visible(timeout=15_000)


def _route(authz: dict, name: str) -> tuple[str, re.Pattern[str]]:
    """Route path and the heading proving the page really rendered for an allowed user."""
    tag = authz["tag"].upper()
    pa, pb, s1 = authz["project_a"], authz["project_b"], authz["class_s1"]
    table = {
        "board_a": (f"/projects/{pa}/board", re.compile(f"Dự án A {tag}")),
        "settings_a": (f"/projects/{pa}/settings", re.compile(f"Dự án A {tag}")),
        "settings_b": (f"/projects/{pb}/settings", re.compile(f"Dự án B {tag}")),
        "teacher_s1": (f"/teacher/courses/{s1}", re.compile(r"Lớp S1")),
        "teacher_list": ("/teacher/courses", re.compile("Lớp phụ trách")),
        "admin_users": ("/admin/users", re.compile("Quản lý người dùng")),
        "courses": ("/courses", re.compile("Môn học")),
        "team_s1": (f"/courses/{s1}/team", re.compile("Môn phân quyền|Thành lập Nhóm")),
    }
    return table[name]


NOT_FOUND_BY_ROUTE = {
    "board_a": "Không tìm thấy dự án",
    "settings_a": "Không tìm thấy dự án",
    "settings_b": "Không tìm thấy dự án",
    "teacher_s1": "Không tìm thấy lớp học",
    "teacher_list": "Không tìm thấy lớp học",
    "admin_users": "Không tìm thấy",
    "courses": "Không tìm thấy môn học",
    "team_s1": "Không tìm thấy môn học",
}

# A locator rendered by the route's own content (not by the parent layout) for the "ok" outcome.
CHILD_ANCHORS = {
    # Seed has no running sprint, so the board's own content is its empty state.
    "board_a": lambda page: page.get_by_text(re.compile("(Nhóm )?[Cc]hưa có Sprint đang chạy")),
    "settings_a": lambda page: page.get_by_role("heading", name="Nhãn", exact=True),
    "settings_b": lambda page: page.get_by_role("heading", name="Nhãn", exact=True),
    "teacher_s1": lambda page: page.get_by_text("Quy định nhóm và tham gia lớp"),
    "teacher_list": lambda page: page.get_by_role("main"),
    "admin_users": lambda page: page.get_by_role("main"),
    "courses": lambda page: page.get_by_role("main"),
    "team_s1": lambda page: page.get_by_role("main"),
}


# (role, route) -> ok | forbidden | notfound
UI_MATRIX = {
    ("dual", "board_a"): "ok",
    ("dual", "settings_a"): "ok",
    ("dual", "settings_b"): "forbidden",
    ("dual", "teacher_list"): "forbidden",
    ("dual", "admin_users"): "forbidden",
    ("member_a", "board_a"): "ok",
    ("member_a", "settings_a"): "forbidden",
    ("leader_b", "board_a"): "notfound",
    ("leader_b", "settings_b"): "ok",
    ("outsider", "board_a"): "notfound",
    ("outsider", "settings_a"): "notfound",
    ("outsider", "team_s1"): "ok",
    ("stranger", "board_a"): "notfound",
    ("stranger", "team_s1"): "notfound",
    ("stranger", "teacher_s1"): "forbidden",
    ("teacher", "board_a"): "ok",
    ("teacher", "settings_a"): "forbidden",
    ("teacher", "teacher_s1"): "ok",
    ("teacher", "courses"): "forbidden",
    ("teacher", "admin_users"): "forbidden",
    ("teacher_other", "teacher_s1"): "notfound",
    ("teacher_other", "board_a"): "notfound",
    ("mixed", "courses"): "ok",
    ("mixed", "team_s1"): "ok",
    ("mixed", "teacher_list"): "ok",
    ("mixed", "teacher_s1"): "notfound",
    ("mixed", "board_a"): "notfound",
    ("mixed", "settings_b"): "forbidden",
    ("admin", "admin_users"): "ok",
    ("admin", "board_a"): "notfound",
    ("admin", "courses"): "forbidden",
    ("admin", "teacher_s1"): "forbidden",
}


@pytest.mark.case_id("AUTHZ_UI_DIRECT_URL")
@pytest.mark.parametrize(("role", "route"), sorted(UI_MATRIX), ids=lambda v: str(v))
def test_direct_url_shows_the_right_state_and_leaks_nothing(
    page: Page, vite_base_url: str, screenshot_dir: Path, authz: dict, role: str, route: str
) -> None:
    outcome = UI_MATRIX[(role, route)]
    path, heading = _route(authz, route)
    _login(page, vite_base_url, screenshot_dir, authz, role)
    page.goto(f"{vite_base_url}{path}", wait_until="domcontentloaded")

    forbidden = page.get_by_text(FORBIDDEN_TEXT).first
    generic_not_found = page.get_by_text(GENERIC_NOT_FOUND_TEXT)
    resource_not_found = page.get_by_text(NOT_FOUND_BY_ROUTE[route]).first
    if outcome == "ok":
        expect(page.get_by_role("heading", name=heading).first).to_be_visible()
        # Layout headings render before the child route; the child anchor proves the page itself loaded.
        expect(CHILD_ANCHORS[route](page).first).to_be_visible()
        expect(forbidden).to_have_count(0)
        expect(resource_not_found).to_have_count(0)
    elif outcome == "forbidden":
        expect(forbidden).to_be_visible()
    else:
        expect(resource_not_found).to_be_visible()
    # The router-level error page ("Không tìm thấy trang") is a crash/unknown route, never a valid denial.
    expect(generic_not_found).to_have_count(0)

    expect(page).to_have_url(re.compile(re.escape(path) + r"$"))
    if outcome == "notfound" and route.endswith(("_a", "_b")):
        # An account that is not a member must not see the name of the project it was refused.
        label = "A" if route.endswith("_a") else "B"
        assert f"Dự án {label} {authz['tag'].upper()}" not in page.inner_text("body")


@pytest.mark.case_id("AUTHZ_UI_SETTINGS_TAB")
@pytest.mark.parametrize(
    ("role", "project", "visible"),
    [
        ("dual", "project_a", True),
        ("dual", "project_b", False),
        ("member_a", "project_a", False),
        ("leader_b", "project_b", True),
    ],
)
def test_settings_tab_follows_the_role_in_that_project(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    authz: dict,
    role: str,
    project: str,
    visible: bool,
) -> None:
    _login(page, vite_base_url, screenshot_dir, authz, role)
    page.goto(f"{vite_base_url}/projects/{authz[project]}/board", wait_until="domcontentloaded")
    expect(page.get_by_role("link", name="Bảng công việc").first).to_be_visible(timeout=15_000)
    expect(page.get_by_role("link", name="Cài đặt", exact=True)).to_have_count(1 if visible else 0)


@pytest.mark.case_id("AUTHZ_UI_GUEST_REDIRECT")
@pytest.mark.parametrize("route", ["board_a", "settings_a", "teacher_s1", "admin_users", "team_s1"])
def test_guest_is_sent_to_login_and_returns_to_the_requested_route(
    page: Page, vite_base_url: str, screenshot_dir: Path, authz: dict, route: str
) -> None:
    path, _heading = _route(authz, route)
    page.goto(f"{vite_base_url}{path}", wait_until="domcontentloaded")
    expect(page).to_have_url(re.compile(r"/login(?:\?|$)"))
    expect(page.get_by_role("heading", name="Đăng nhập vào UTask")).to_be_visible()
    assert authz["tag"] not in page.inner_text("body")
    # After signing in with a permitted account the app returns to the requested route.
    permitted = {
        "board_a": "dual",
        "settings_a": "dual",
        "teacher_s1": "teacher",
        "admin_users": "admin",
        "team_s1": "dual",
    }[route]
    LoginPage(page, vite_base_url, screenshot_dir).login(
        _email(authz, permitted), authz["password"]
    )
    expect(page).to_have_url(re.compile(re.escape(path) + r"$"), timeout=15_000)


@pytest.mark.case_id("AUTHZ_UI_SESSION_ISOLATION")
def test_switching_accounts_in_one_browser_does_not_show_previous_account_data(
    page: Page, vite_base_url: str, screenshot_dir: Path, authz: dict
) -> None:
    tag = authz["tag"].upper()
    _login(page, vite_base_url, screenshot_dir, authz, "dual")
    page.goto(f"{vite_base_url}/projects/{authz['project_a']}/board", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name=re.compile(f"Dự án A {tag}")).first).to_be_visible(
        timeout=15_000
    )

    page.get_by_role("button", name=re.compile(re.escape(_email(authz, "dual")))).click()
    page.get_by_role("menuitem", name="Đăng xuất").click()
    expect(page).to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)

    storage = page.evaluate(
        "() => JSON.stringify([localStorage, sessionStorage].map(s => Object.entries(s)))"
    )
    assert _email(authz, "dual") not in storage
    assert authz["project_a"] not in storage

    LoginPage(page, vite_base_url, screenshot_dir).login(
        _email(authz, "outsider"), authz["password"]
    )
    LoginPage(page, vite_base_url, screenshot_dir).expect_logged_in()
    page.goto(f"{vite_base_url}/projects", wait_until="domcontentloaded")
    expect(page.get_by_text("Chưa có dự án").first).to_be_visible(timeout=15_000)
    assert f"Dự án A {tag}" not in page.inner_text("body")
    page.goto(f"{vite_base_url}/projects/{authz['project_a']}/board", wait_until="domcontentloaded")
    expect(page.get_by_text("Không tìm thấy dự án").first).to_be_visible()
    assert _email(authz, "dual") not in page.inner_text("body")


@pytest.mark.case_id("AUTHZ_UI_REVOKED_SESSION")
def test_revoked_session_is_sent_to_login_on_next_navigation(
    page: Page, vite_base_url: str, screenshot_dir: Path, authz: dict
) -> None:
    _login(page, vite_base_url, screenshot_dir, authz, "member_a")
    page.goto(f"{vite_base_url}/projects", wait_until="domcontentloaded")
    expect(page.get_by_role("navigation", name="Điều hướng chính")).to_be_visible(timeout=15_000)

    admin = _api(authz, "admin")
    revoked = admin.request(
        "POST", f"/api/auth/admin/users/{authz['users']['member_a']['id']}/sessions/revoke-all", {}
    )
    assert revoked.status == 200

    # Client-side navigation: the next API call is rejected with a revoked token, refresh also fails.
    page.get_by_role("navigation", name="Điều hướng chính").get_by_role(
        "link", name="Môn học"
    ).click()
    expect(page).to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
    expect(page.get_by_role("heading", name="Đăng nhập vào UTask")).to_be_visible()


@pytest.mark.case_id("AUTHZ_UI_EXPIRED_SESSION")
def test_losing_the_session_cookie_ends_the_session_on_reload(
    page: Page, vite_base_url: str, screenshot_dir: Path, authz: dict
) -> None:
    _login(page, vite_base_url, screenshot_dir, authz, "leader_b")
    page.goto(f"{vite_base_url}/projects/{authz['project_b']}/board", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name=re.compile("Dự án B")).first).to_be_visible(
        timeout=15_000
    )
    page.context.clear_cookies()
    page.reload(wait_until="domcontentloaded")
    expect(page).to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
    assert authz["tag"].upper() not in page.inner_text("body")
