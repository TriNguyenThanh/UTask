"""Classroom and group lifecycle against the real backend (T2).

Journey: Teacher -> Student -> Leader -> Member -> Teacher. The scenarios run in order and share one
class created by the teacher through the UI (`journey` fixture), so every step builds on real data of
the previous one. Negative scenarios that would poison that class use their own class.
Local Docker data only; `seed_classroom_lifecycle_fixtures.py` creates the accounts with a random tag.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest
from backend_api_support import ApiSession, seed_lifecycle_fixtures
from pages import LoginPage
from playwright.sync_api import Page, expect
from student_import_files import (
    XLSX_MIME,
    build_csv,
    build_xlsx,
    build_xlsx_with_unterminated_deflate_stream,
)

expect.set_options(timeout=15_000)

GROUP_MIN, GROUP_MAX = 2, 3


# ---------------------------------------------------------------- fixtures and helpers


@pytest.fixture(scope="module")
def life() -> dict:
    return seed_lifecycle_fixtures()


@pytest.fixture(scope="module")
def journey() -> dict:
    """State shared by the ordered journey scenarios (class id, group ids, invite code)."""
    return {}


def _user(life: dict, key: str) -> dict:
    return life["users"][key]


def _api(life: dict, key: str) -> ApiSession:
    sessions = life.setdefault("_sessions", {})
    if key not in sessions:
        sessions[key] = ApiSession(_user(life, key)["email"], life["password"])
    return sessions[key]


def _login(page: Page, base: str, shots: Path, life: dict, key: str) -> None:
    login = LoginPage(page, base, shots)
    login.open()
    login.login(_user(life, key)["email"], life["password"])
    expect(page).not_to_have_url(re.compile(r"/login(?:\?|$)"), timeout=15_000)
    expect(page.get_by_label("Điều hướng chính").first).to_be_visible(timeout=15_000)


def _class_id(journey: dict) -> str:
    if "class_id" not in journey:
        pytest.skip(
            "Bước tạo lớp của hành trình chưa thành công nên các bước sau không có dữ liệu để chạy."
        )
    return journey["class_id"]


def _class_api(api: ApiSession, class_id: str) -> dict:
    result = api.get(f"/api/classroom/classes/{class_id}/")
    assert result.status == 200, result.label
    return result.data


def _enrolled_ids(api: ApiSession, class_id: str) -> set[str]:
    """User ids with an ACTIVE enrollment."""
    result = api.get(f"/api/classroom/classes/{class_id}/enrollments/")
    assert result.status == 200, result.label
    return {row["user_id"] for row in result.data if row["status"] == "ACTIVE"}


# ---------------------------------------------------------------- J01 teacher creates the class


@pytest.mark.case_id("LIFECYCLE_J01")
def test_teacher_creates_class_with_new_course_through_ui(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    tag = life["tag"].upper()
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    page.goto(f"{vite_base_url}/teacher/courses", wait_until="domcontentloaded")
    page.get_by_role("button", name="Tạo lớp").first.click()
    dialog = page.get_by_role("dialog", name="Tạo lớp")
    dialog.get_by_label("Môn học").select_option(label="+ Tạo môn học mới")
    dialog.get_by_label("Mã môn mới").fill(f"LCJ{tag}")
    dialog.get_by_label("Tên môn mới").fill(f"Môn hành trình {tag}")
    dialog.get_by_label("Mã lớp").fill(f"LCJ1{tag}")
    dialog.get_by_label("Học kỳ").fill("2026-2")
    dialog.get_by_label("Tên lớp").fill(f"Lớp hành trình {tag}")
    dialog.get_by_label("Ngày bắt đầu").fill("2026-01-01")
    dialog.get_by_label("Ngày kết thúc").fill("2026-12-31")
    dialog.get_by_label("Sĩ số nhóm tối thiểu").fill(str(GROUP_MIN))
    dialog.get_by_label("Sĩ số nhóm tối đa").fill(str(GROUP_MAX))
    dialog.get_by_role("button", name="Tạo lớp").click()

    expect(page).to_have_url(re.compile(r"/teacher/courses/[0-9a-f-]{36}$"))
    class_id = page.url.rsplit("/", 1)[-1]
    journey["class_id"] = class_id
    expect(page.get_by_role("heading", name=f"Lớp hành trình {tag}").first).to_be_visible()

    teacher = _api(life, "teacher")
    cls = _class_api(teacher, class_id)
    assert (cls["status"], cls["grouping_phase"]) == ("OPEN", "FORMING")
    assert (cls["group_min_size"], cls["group_max_size"]) == (GROUP_MIN, GROUP_MAX)
    assert cls["primary_teacher_id"] == _user(life, "teacher")["id"]
    assert cls["enrolled_count"] == 0

    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name=f"Lớp hành trình {tag}").first).to_be_visible()
    # Another teacher must not see the class.
    assert (
        _api(life, "teacher_other").get(f"/api/classroom/classes/{class_id}/").label
        == "404 RESOURCE_NOT_FOUND"
    )


# ---------------------------------------------------------------- J02-J04 import


def _open_import(page: Page, base: str, class_id: str) -> None:
    page.goto(f"{base}/teacher/courses/{class_id}/students/import", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Nhập danh sách sinh viên")).to_be_visible()


def _upload(page: Page, name: str, content: bytes, mime: str) -> None:
    page.locator('input[type="file"]').set_input_files(
        {"name": name, "mimeType": mime, "buffer": content}
    )


def _student_rows(life: dict, keys: list[str]) -> list[list[str]]:
    return [
        [
            _user(life, key)["student_id"],
            _user(life, key)["email"],
            "Nguyễn Văn" if index % 2 else "Trần Thị",
            f"Sinh viên {key.upper()}",
        ]
        for index, key in enumerate(keys)
    ]


@pytest.mark.case_id("LIFECYCLE_J02")
def test_teacher_imports_real_xlsx_and_roster_survives_reload(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    keys = ["s1", "s2", "s3", "s4", "s5", "s6"]
    rows = _student_rows(life, keys)
    rows[2][1] = ""  # s3: MSSV only, lowercase (matches an existing account case-insensitively)
    rows[2][0] = rows[2][0].lower()
    rows[1][0] = ""  # s2: email only
    content = build_xlsx([["MSSV", "Email", "Họ", "Tên"], *rows])

    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    requests: list[str] = []
    page.on(
        "request",
        lambda r: requests.append(r.url) if r.method == "POST" and "/students/" in r.url else None,
    )
    _open_import(page, vite_base_url, class_id)
    _upload(page, "danh-sach.xlsx", content, XLSX_MIME)
    confirm = page.get_by_role("button", name="Xác nhận nhập (6 dòng)")
    expect(confirm).to_be_visible()
    confirm.click()

    summary = page.locator('dl[aria-label="Tóm tắt kết quả"]')
    expect(summary).to_be_visible()
    expect(summary.locator("div").filter(has_text="Đã thêm vào lớp").locator("dd")).to_have_text(
        "6"
    )
    expect(summary.locator("div").filter(has_text="Không thêm được").locator("dd")).to_have_text(
        "0"
    )
    assert len(requests) == 1, requests

    teacher = _api(life, "teacher")
    assert _class_api(teacher, class_id)["enrolled_count"] == 6
    enrolled = _enrolled_ids(teacher, class_id)
    assert enrolled == {_user(life, k)["id"] for k in keys}

    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/students", wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="Tất cả (6)")).to_be_visible()
    expect(page.get_by_text(_user(life, "s1")["student_id"]).first).to_be_visible()


def _valid_xlsx_bytes() -> bytes:
    return build_xlsx([["MSSV", "Email"], ["ZZ000001", "a@utask.local"]])


INVALID_FILES = [
    pytest.param(
        "danh-sach.pdf",
        lambda: b"%PDF-1.4 fake",
        "application/pdf",
        "Chỉ nhận file CSV",
        id="wrong-extension",
    ),
    pytest.param("rong.csv", lambda: b"", "text/csv", "File trống", id="empty-file"),
    pytest.param(
        "thieu-cot.csv",
        lambda: build_csv([["Họ", "Tên"], ["A", "B"]]),
        "text/csv",
        "Thiếu cột định danh",
        id="no-identity-column",
    ),
    pytest.param(
        "chi-tieu-de.csv",
        lambda: build_csv([["MSSV", "Email"]]),
        "text/csv",
        "chưa có sinh viên nào",
        id="header-only",
    ),
    pytest.param(
        "rac.xlsx",
        lambda: b"not a real zip archive",
        XLSX_MIME,
        "Thiếu cột định danh",
        id="garbage-bytes-named-xlsx",
    ),
    pytest.param(
        "qua-nhieu-dong.csv",
        lambda: build_csv(
            [["MSSV", "Email"], *[[f"ZZ{n:06d}", f"limit{n}@utask.local"] for n in range(2001)]]
        ),
        "text/csv",
        "vượt giới hạn 2000 dòng",
        id="over-2000-rows",
    ),
    pytest.param(
        "qua-nang.csv",
        lambda: build_csv(
            [
                ["MSSV", "Email", "Ghi chu"],
                ["ZZ000001", "big@utask.local", "x" * (1024 * 1024 + 10)],
            ]
        ),
        "text/csv",
        "File lớn hơn 1024 KB",
        id="over-1mb",
    ),
]


@pytest.mark.case_id("LIFECYCLE_J03")
@pytest.mark.parametrize(("name", "make_content", "mime", "message"), INVALID_FILES)
def test_invalid_import_file_is_rejected_before_any_request(
    page: Page,
    vite_base_url: str,
    screenshot_dir: Path,
    life: dict,
    journey: dict,
    name: str,
    make_content,
    mime: str,
    message: str,
) -> None:
    class_id = _class_id(journey)
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    sent: list[str] = []
    page.on(
        "request",
        lambda r: sent.append(r.url) if r.method == "POST" and "/students/" in r.url else None,
    )
    _open_import(page, vite_base_url, class_id)
    _upload(page, name, make_content(), mime)

    expect(
        page.locator('[role="alert"]')
        .filter(has_text="Không dùng được file này")
        .get_by_text(message)
    ).to_be_visible()
    expect(page.get_by_role("button", name=re.compile(r"Xác nhận nhập"))).to_have_count(0)
    page.wait_for_load_state("networkidle")
    assert sent == []
    assert _class_api(_api(life, "teacher"), class_id)["enrolled_count"] == 6


def _summary_value(page: Page, label: str) -> str:
    box = page.locator('dl[aria-label="Tóm tắt kết quả"] > div').filter(has_text=label)
    return box.first.locator("dd").inner_text().strip()


@pytest.mark.case_id("LIFECYCLE_J04")
def test_mixed_import_blocks_bad_rows_and_reimport_is_idempotent(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    s7, s8, s1 = _user(life, "s7"), _user(life, "s8"), _user(life, "s1")
    teacher_other = _user(life, "teacher_other")
    rows = [
        [s7["student_id"], s7["email"], "Lê", "Hữu Đạt"],  # valid
        [
            "",
            s7["email"],
            "Lê",
            "Hữu Đạt",
        ],  # same email again -> duplicate in file (warning, still sent)
        ["ZZ-BAD-EMAIL", "khong-phai-email", "Sai", "Email"],  # client error, never sent
        ["", "", "Thiếu", "Định danh"],  # client error, never sent
        ["", teacher_other["email"], "Giảng", "Viên"],  # teacher account must not become a student
        [f"NOACC{life['tag'].upper()}", "", "Chỉ", "MSSV"],  # unknown MSSV without email
        [
            s1["student_id"],
            f"xungdot.{life['tag']}@utask.local",
            "Xung",
            "Đột",
        ],  # new email + MSSV of s1 -> identity conflict
        ["", s8["email"], "Võ", "Thị Hạnh"],  # valid
    ]
    content = build_csv([["mssv", "email", "ho", "ten"], *rows], delimiter=";")

    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    sent: list[dict] = []
    page.on(
        "request",
        lambda r: (
            sent.append(r.post_data_json)
            if r.method == "POST" and r.url.endswith(f"/classes/{class_id}/students/")
            else None
        ),
    )
    _open_import(page, vite_base_url, class_id)
    _upload(page, "hon-hop.csv", content, "text/csv")
    expect(page.get_by_text("Dòng lỗi").first).to_be_visible()
    expect(page.get_by_role("button", name="Xác nhận nhập (6 dòng)")).to_be_visible()
    page.get_by_role("button", name="Xác nhận nhập (6 dòng)").click()
    expect(page.locator('dl[aria-label="Tóm tắt kết quả"]')).to_be_visible()

    assert len(sent) == 1 and len(sent[0]["students"]) == 6
    sent_emails = {s.get("email") for s in sent[0]["students"]}
    assert "khong-phai-email" not in sent_emails
    expect(page.get_by_text("Email thuộc giảng viên hoặc quản trị viên").first).to_be_visible()
    expect(page.get_by_text("Chỉ có MSSV và chưa có tài khoản khớp").first).to_be_visible()
    expect(page.get_by_text("Email và MSSV thuộc hai người khác nhau").first).to_be_visible()
    assert _summary_value(page, "Đã thêm vào lớp") == "2"
    # Same email twice in one file: the second row is reported as a duplicate, not enrolled twice.
    expect(
        page.get_by_text("Trùng email hoặc MSSV với một dòng khác trong cùng lô gửi.").first
    ).to_be_visible()
    assert _summary_value(page, "Dòng trùng") == "1"

    teacher = _api(life, "teacher")
    enrolled = _enrolled_ids(teacher, class_id)
    assert s7["id"] in enrolled and s8["id"] in enrolled
    assert teacher_other["id"] not in enrolled
    assert len(enrolled) == 8
    # Reload + another role: the roster the student sees is consistent (student cannot list it).
    assert _api(life, "s1").get(f"/api/classroom/classes/{class_id}/enrollments/").status == 403

    replay_key = str(uuid.UUID(int=int(life["tag"], 16)))
    body = {"students": [{"row_number": 2, "email": s7["email"], "student_id": s7["student_id"]}]}
    again = teacher.write(
        "POST", f"/api/classroom/classes/{class_id}/students/", body, key=replay_key
    )
    assert again.status == 200
    assert again.data["summary"]["enrolled"] == 0 and again.data["summary"]["already_enrolled"] == 1
    replay = teacher.write(
        "POST", f"/api/classroom/classes/{class_id}/students/", body, key=replay_key
    )
    assert (
        replay.status == 200 and replay.data == again.data
    )  # same Idempotency-Key replays the stored result
    assert len(_enrolled_ids(teacher, class_id)) == 8


# ---------------------------------------------------------------- J05-J09 students, leader, members


def _member_page(browser, base: str, shots: Path, life: dict, key: str) -> Page:
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, timezone_id="Asia/Ho_Chi_Minh"
    )
    member = context.new_page()
    member.set_default_timeout(15_000)
    _login(member, base, shots, life, key)
    return member


def _group_of(api: ApiSession, class_id: str) -> dict | None:
    result = api.get(f"/api/classroom/classes/{class_id}/my-group/")
    assert result.status == 200, result.label
    return result.data


def _members(api: ApiSession, group_id: str) -> dict[str, str]:
    """user id -> role for ACTIVE members."""
    result = api.get(f"/api/classroom/groups/{group_id}/members/")
    assert result.status == 200, result.label
    return {m["user_id"]: m["role"] for m in result.data if m["status"] == "ACTIVE"}


@pytest.mark.case_id("LIFECYCLE_J05")
def test_enrolled_student_creates_group_and_becomes_leader(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    tag = life["tag"].upper()
    # Not enrolled: the class does not exist for this student.
    outsider = _member_page(browser, vite_base_url, screenshot_dir, life, "s_late")
    outsider.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(outsider.get_by_text("Không tìm thấy môn học").first).to_be_visible()
    expect(outsider.get_by_role("button", name="Tạo nhóm mới")).to_have_count(0)
    assert (
        _api(life, "s_late").get(f"/api/classroom/classes/{class_id}/my-group/").label
        == "404 RESOURCE_NOT_FOUND"
    )
    outsider.context.close()

    _login(page, vite_base_url, screenshot_dir, life, "s1")
    page.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible()
    page.get_by_role("button", name="Tạo nhóm mới").first.click()
    dialog = page.get_by_role("dialog", name="Tạo nhóm mới")
    dialog.get_by_label("Tên nhóm").fill(f"Nhóm Alpha {tag}")
    dialog.get_by_role("button", name=re.compile(r"^Tạo nhóm")).click()
    expect(page.get_by_role("heading", name="Mã mời nhóm")).to_be_visible()

    s1 = _api(life, "s1")
    group = _group_of(s1, class_id)
    assert group["name"] == f"Nhóm Alpha {tag}" and group["leader_id"] == _user(life, "s1")["id"]
    journey["group_id"] = group["id"]
    assert _members(s1, group["id"]) == {_user(life, "s1")["id"]: "LEADER"}
    # Creating a second group while leading one is refused.
    second = s1.write(
        "POST", "/api/classroom/groups/", {"class_id": class_id, "name": f"Nhóm thứ hai {tag}"}
    )
    assert second.status == 409 and second.code == "ALREADY_IN_GROUP"

    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Mã mời nhóm")).to_be_visible()
    teacher = _api(life, "teacher")
    assert (
        teacher.get(f"/api/classroom/groups/{group['id']}/").data["leader_id"]
        == _user(life, "s1")["id"]
    )
    assert _class_api(teacher, class_id)["active_group_count"] == 1


@pytest.mark.case_id("LIFECYCLE_J06")
def test_members_join_by_code_until_group_is_full(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["group_id"]
    _login(page, vite_base_url, screenshot_dir, life, "s1")
    page.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    # A freshly created group has no active code yet, so the button reads "Bật mã mời".
    page.get_by_role("button", name=re.compile(r"^(Bật mã mời|Tạo mã mới)$")).click()
    code = page.get_by_role("region", name="Mã mời nhóm").locator("code").inner_text().strip()
    assert len(code) == 12
    journey["invite_code"] = code

    # s2 joins through the UI.
    member = _member_page(browser, vite_base_url, screenshot_dir, life, "s2")
    member.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    member.get_by_role("button", name="Tham gia nhóm bằng mã").click()
    dialog = member.get_by_role("dialog", name="Tham gia nhóm bằng mã")
    dialog.get_by_role("textbox").fill("KHONGDUNG123")
    dialog.get_by_role("button", name="Tham gia").click()
    expect(dialog.get_by_role("alert")).to_be_visible()
    assert _group_of(_api(life, "s2"), class_id) is None
    dialog.get_by_role("textbox").fill(code)
    dialog.get_by_role("button", name="Tham gia").click()
    expect(member.get_by_role("heading", name=re.compile("^Thành viên "))).to_be_visible()
    member.context.close()

    # s3 joins (API) -> group reaches group_max_size.
    assert (
        _api(life, "s3").write("POST", "/api/classroom/groups/join/", {"code": code}).status == 201
    )
    s1 = _api(life, "s1")
    roles = _members(s1, group_id)
    assert roles == {
        _user(life, "s1")["id"]: "LEADER",
        _user(life, "s2")["id"]: "MEMBER",
        _user(life, "s3")["id"]: "MEMBER",
    }
    assert len(roles) == GROUP_MAX

    # Boundary: a fourth student is refused in the UI and the API; nothing changes.
    late = _member_page(browser, vite_base_url, screenshot_dir, life, "s4")
    late.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    late.get_by_role("button", name="Tham gia nhóm bằng mã").click()
    full = late.get_by_role("dialog", name="Tham gia nhóm bằng mã")
    full.get_by_role("textbox").fill(code)
    full.get_by_role("button", name="Tham gia").click()
    expect(full.get_by_role("alert")).to_be_visible()
    late.context.close()
    refused = _api(life, "s4").write("POST", "/api/classroom/groups/join/", {"code": code})
    assert refused.label == "409 GROUP_FULL"
    assert _group_of(_api(life, "s4"), class_id) is None
    assert (
        _api(life, "s2").write("POST", "/api/classroom/groups/join/", {"code": code}).label
        == "409 ALREADY_IN_GROUP"
    )

    # Reload as the leader: three members, and the teacher sees the same group.
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name=re.compile("^Thành viên "))).to_be_visible()
    group = _api(life, "teacher").get(f"/api/classroom/groups/{group_id}/").data
    assert group["member_count"] == GROUP_MAX


@pytest.mark.case_id("LIFECYCLE_J07")
def test_member_has_no_leader_controls_and_backend_refuses_leader_commands(
    browser, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["group_id"]
    member = _member_page(browser, vite_base_url, screenshot_dir, life, "s2")
    member.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(member.get_by_role("heading", name="Hồ sơ của bạn trong nhóm")).to_be_visible()
    expect(member.get_by_role("button", name="Rời nhóm")).to_be_enabled()
    for name in (
        "Tạo mã mới",
        "Tắt mã",
        "Chuyển quyền",
        "Loại",
        "Lưu tuyển thành viên",
        "Lưu bản nháp",
    ):
        expect(member.get_by_role("button", name=name, exact=True)).to_have_count(0)
    expect(member.get_by_role("heading", name="Mã mời nhóm")).to_have_count(0)
    member.context.close()

    s2 = _api(life, "s2")
    version = s2.get(f"/api/classroom/groups/{group_id}/").data["source_version"]
    s3_id = _user(life, "s3")["id"]
    leader_only = [
        ("POST", f"/api/classroom/groups/{group_id}/invite-code/", {"version": version}),
        (
            "POST",
            f"/api/classroom/groups/{group_id}/transfer-leader/",
            {"version": version, "reason": "Thử", "user_id": s3_id},
        ),
        (
            "POST",
            f"/api/classroom/groups/{group_id}/remove-member/",
            {"version": version, "reason": "Thử", "user_id": s3_id},
        ),
        (
            "PUT",
            f"/api/classroom/groups/{group_id}/topic/",
            {"title": "Đề tài", "summary": "Tóm tắt"},
        ),
    ]
    for method, path, body in leader_only:
        assert s2.write(method, path, body).label == "403 LEADER_PERMISSION_REQUIRED", path
    class_version = _class_api(s2, class_id)["version"]
    assert (
        s2.write(
            "POST",
            f"/api/classroom/classes/{class_id}/lock-grouping/",
            {"version": class_version, "force": True},
        ).label
        == "403 PERMISSION_DENIED"
    )
    # Nothing changed.
    assert len(_members(_api(life, "s1"), group_id)) == GROUP_MAX
    assert _class_api(_api(life, "teacher"), class_id)["grouping_phase"] == "FORMING"


@pytest.mark.case_id("LIFECYCLE_J08")
def test_topic_goes_draft_submit_revision_resubmit_approve_across_roles(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["group_id"]
    topic_path = f"/api/classroom/groups/{group_id}/topic/"
    _login(page, vite_base_url, screenshot_dir, life, "s1")
    page.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    page.get_by_label("Tên đề tài").fill("Hệ thống quản lý đồ án")
    page.get_by_label("Tóm tắt đề tài").fill("Quản lý nhóm, đề tài và tiến độ đồ án.")
    page.get_by_role("button", name="Lưu bản nháp").click()
    expect(page.get_by_text("BẢN NHÁP", exact=True)).to_be_visible()
    draft = _api(life, "s1").get(topic_path)
    assert draft.status == 200, draft.label
    assert draft.data is not None, draft.label
    assert draft.data["status"] == "DRAFT"
    page.get_by_role("button", name="Nộp đề tài đã lưu").click()
    expect(page.get_by_text("Đã gửi đề tài cho Giảng viên xét duyệt.")).to_be_visible()
    pending = _api(life, "s1").get(topic_path)
    assert pending.status == 200, pending.label
    assert pending.data is not None, pending.label
    assert pending.data["status"] == "PENDING"

    # Member sees the topic read-only; a pending topic cannot be edited by anyone.
    member = _member_page(browser, vite_base_url, screenshot_dir, life, "s3")
    member.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(member.get_by_role("heading", name="Hệ thống quản lý đồ án")).to_be_visible()
    expect(member.get_by_label("Tên đề tài")).to_have_count(0)
    member.context.close()
    # Pending topic is locked for editing even with the current version (a stale version would only prove VERSION_CONFLICT).
    current = _api(life, "s1").get(topic_path).data["version"]
    locked = _api(life, "s1").write(
        "PUT", topic_path, {"title": "Sửa khi đang chờ", "summary": "x", "version": current}
    )
    assert locked.status == 409 and locked.code != "VERSION_CONFLICT", locked.label

    # Teacher asks for a revision through the UI; the other teacher cannot review.
    review_url = f"{vite_base_url}/teacher/courses/{class_id}/teams/{group_id}"
    teacher_page = _member_page(browser, vite_base_url, screenshot_dir, life, "teacher")
    teacher_page.goto(review_url, wait_until="domcontentloaded")
    teacher_page.get_by_label("Kết quả xét duyệt").select_option("REVISION_REQUESTED")
    teacher_page.get_by_role("button", name="Lưu kết quả xét duyệt").click()
    # Feedback is mandatory for a revision request: the browser blocks the submit, nothing is sent.
    assert (
        teacher_page.get_by_label("Phản hồi cho nhóm").evaluate("e => e.validity.valueMissing")
        is True
    )
    assert _api(life, "s1").get(topic_path).data["status"] == "PENDING"
    teacher_page.get_by_label("Phản hồi cho nhóm").fill("Cần bổ sung phạm vi và công nghệ.")
    with teacher_page.expect_response(
        lambda r: r.url.endswith("/topic/review/")
    ) as review_response:
        teacher_page.get_by_role("button", name="Lưu kết quả xét duyệt").click()
    assert review_response.value.status == 200, review_response.value.text()
    # The review form unmounts once the topic leaves PENDING, so the UI proof is the feedback in the topic section.
    topic_section = teacher_page.get_by_role("region", name="Đề tài đồ án")
    expect(topic_section.get_by_text("Cần bổ sung phạm vi và công nghệ.")).to_be_visible()
    expect(teacher_page.get_by_role("button", name="Lưu kết quả xét duyệt")).to_have_count(0)
    topic = _api(life, "s1").get(topic_path).data
    assert (
        topic["status"] == "REVISION_REQUESTED"
        and topic["teacher_feedback"] == "Cần bổ sung phạm vi và công nghệ."
    )
    assert (
        _api(life, "teacher_other")
        .write(
            "POST", f"{topic_path}review/", {"decision": "APPROVED", "version": topic["version"]}
        )
        .label
        == "404 RESOURCE_NOT_FOUND"
    )

    # Leader reloads, sees the feedback, edits and resubmits; teacher approves.
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_text("Cần bổ sung phạm vi và công nghệ.")).to_be_visible()
    page.get_by_label("Mục tiêu đề tài").fill("Hoàn thành MVP trong học kỳ.")
    page.get_by_role("button", name="Lưu bản nháp").click()
    expect(page.get_by_text("Đã lưu bản nháp đề tài.")).to_be_visible()
    page.get_by_role("button", name="Nộp đề tài đã lưu").click()
    expect(page.get_by_text("Đã gửi đề tài cho Giảng viên xét duyệt.")).to_be_visible()

    teacher_page.reload(wait_until="domcontentloaded")
    teacher_page.get_by_label("Kết quả xét duyệt").select_option("APPROVED")
    teacher_page.get_by_role("button", name="Lưu kết quả xét duyệt").click()
    expect(teacher_page.get_by_role("button", name="Lưu kết quả xét duyệt")).to_have_count(0)
    expect(
        teacher_page.get_by_role("region", name="Đề tài đồ án").get_by_text(
            "Hoàn thành MVP trong học kỳ."
        )
    ).to_be_visible()
    teacher_page.context.close()
    final = _api(life, "s3").get(topic_path).data
    assert final["status"] == "APPROVED" and final["objectives"] == "Hoàn thành MVP trong học kỳ."


@pytest.mark.case_id("LIFECYCLE_J09")
def test_leader_must_transfer_leadership_before_leaving(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["group_id"]
    s1_id, s2_id, s3_id = (_user(life, k)["id"] for k in ("s1", "s2", "s3"))
    s1, s2 = _api(life, "s1"), _api(life, "s2")
    version = s1.get(f"/api/classroom/groups/{group_id}/").data["source_version"]

    # Leader with members left: backend demands a successor, UI disables the button.
    refused = s1.write(
        "POST",
        f"/api/classroom/groups/{group_id}/leave/",
        {"version": version, "reason": "Muốn rời nhóm"},
    )
    assert refused.label == "409 LEADER_SUCCESSOR_REQUIRED"
    assert _members(s1, group_id)[s1_id] == "LEADER"
    _login(page, vite_base_url, screenshot_dir, life, "s1")
    page.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="Rời nhóm")).to_be_disabled()

    # Transfer to an ACTIVE member through the UI with a reason.
    s2_name = s2.get(f"/api/classroom/groups/{group_id}/members/").data
    s2_name = next(m["profile"]["display_name"] for m in s2_name if m["user_id"] == s2_id)
    row = page.get_by_role("row").filter(has_text=s2_name)
    row.get_by_role("button", name=re.compile("Chuyển quyền")).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("textbox").fill("Bàn giao cho bạn phụ trách phần còn lại")
    dialog.get_by_role("button", name="Chuyển quyền", exact=True).click()
    expect(page.get_by_text("Đã chuyển quyền Trưởng nhóm.")).to_be_visible()
    assert _members(s1, group_id)[s2_id] == "LEADER" and _members(s1, group_id)[s1_id] == "MEMBER"

    # A client holding the pre-transfer version is refused.
    conflict = s2.write(
        "POST",
        f"/api/classroom/groups/{group_id}/transfer-leader/",
        {"version": version, "reason": "Cũ", "user_id": s3_id},
    )
    assert conflict.label == "409 VERSION_CONFLICT"
    assert _members(s1, group_id)[s2_id] == "LEADER"
    # Transferring to a student outside the group is refused.
    outsider = s2.write(
        "POST",
        f"/api/classroom/groups/{group_id}/transfer-leader/",
        {
            "version": s2.get(f"/api/classroom/groups/{group_id}/").data["source_version"],
            "reason": "Sai",
            "user_id": _user(life, "s4")["id"],
        },
    )
    assert outsider.status == 404

    # The former leader (now a member) leaves through the UI; history is kept, group continues.
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("button", name="Rời nhóm")).to_be_enabled()
    page.get_by_role("button", name="Rời nhóm").click()
    leave = page.get_by_role("dialog")
    leave.get_by_role("textbox").fill("Chuyển sang nhóm khác")
    leave.get_by_role("button", name="Rời nhóm", exact=True).click()
    expect(page.get_by_text("Bạn đã rời nhóm.")).to_be_visible()
    assert _group_of(s1, class_id) is None
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible()
    roles = _members(s2, group_id)
    assert roles == {s2_id: "LEADER", s3_id: "MEMBER"}
    assert _api(life, "teacher").get(f"/api/classroom/groups/{group_id}/").data["member_count"] == 2


def _create_group_api(api: ApiSession, class_id: str, name: str) -> dict:
    result = api.write("POST", "/api/classroom/groups/", {"class_id": class_id, "name": name})
    assert result.status == 201, result.label
    return result.data


@pytest.mark.case_id("LIFECYCLE_J10_UI")
def test_sole_leader_can_dissolve_group_from_ui(
    browser, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    s7, teacher = _api(life, "s7"), _api(life, "teacher")
    old_group_id = _create_group_api(s7, class_id, f"Nhóm giải thể {life['tag'].upper()}")["id"]
    assert _members(s7, old_group_id) == {_user(life, "s7")["id"]: "LEADER"}, (
        "Điều kiện đầu: s7 là Trưởng nhóm duy nhất"
    )
    sole = _member_page(browser, vite_base_url, screenshot_dir, life, "s7")
    leave_bodies: list[dict] = []
    sole.on(
        "request",
        lambda r: (
            leave_bodies.append(r.post_data_json or {})
            if r.method == "POST" and r.url.endswith(f"/groups/{old_group_id}/leave/")
            else None
        ),
    )
    try:
        sole.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
        expect(sole.get_by_role("heading", name="Mã mời nhóm")).to_be_visible()
        expect(sole.get_by_role("button", name="Rời nhóm")).to_have_count(0)
        dissolve = sole.get_by_role("button", name="Giải thể nhóm")
        expect(dissolve).to_be_enabled()

        # Cancelling changes nothing and sends nothing.
        dissolve.click()
        dialog = sole.get_by_role("dialog")
        expect(dialog.get_by_text("thành viên duy nhất của nhóm", exact=False)).to_be_visible()
        expect(dialog.get_by_text("không thể hoàn tác", exact=False)).to_be_visible()
        dialog.get_by_role("button", name="Hủy").click()
        expect(dialog).to_have_count(0)
        assert leave_bodies == []
        assert _group_of(s7, class_id)["id"] == old_group_id

        # A reason is required; then the confirmed request carries the dissolve flag.
        dissolve.click()
        dialog.get_by_role("button", name="Giải thể nhóm").click()
        expect(dialog.get_by_role("alert")).to_be_visible()
        assert leave_bodies == []
        dialog.get_by_label("Lý do").fill("Nhóm không còn hoạt động")
        dialog.get_by_role("button", name="Giải thể nhóm").click()

        expect(sole.get_by_text("Đã giải thể nhóm.").first).to_be_visible()
        expect(sole.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible()
        expect(sole.get_by_role("button", name="Giải thể nhóm")).to_have_count(0)
        assert len(leave_bodies) == 1
        assert leave_bodies[0]["dissolve_if_sole_member"] is True
        assert leave_bodies[0]["reason"] == "Nhóm không còn hoạt động"
    finally:
        sole.context.close()

    assert teacher.get(f"/api/classroom/groups/{old_group_id}/").data["status"] == "ARCHIVED"
    assert _group_of(s7, class_id) is None
    # The freed student can start again; later journey steps keep a group for s7.
    journey["s7_group_id"] = _create_group_api(
        s7, class_id, f"Nhóm mới sau giải thể {life['tag'].upper()}"
    )["id"]


# ---------------------------------------------------------------- J11-J13 locking grouping


def _lock_bodies(page: Page, class_id: str) -> list[dict]:
    bodies: list[dict] = []
    page.on(
        "request",
        lambda r: (
            bodies.append(r.post_data_json or {})
            if r.method == "POST" and r.url.endswith(f"/classes/{class_id}/lock-grouping/")
            else None
        ),
    )
    return bodies


@pytest.mark.case_id("LIFECYCLE_J11")
def test_teacher_locks_grouping_forcing_only_after_explicit_confirmation(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    teacher = _api(life, "teacher")
    # Default preconditions fail: students without a group, and a group under the minimum size.
    version = _class_api(teacher, class_id)["version"]
    unmet = teacher.write(
        "POST", f"/api/classroom/classes/{class_id}/lock-grouping/", {"version": version}
    )
    assert unmet.label == "409 GROUPING_PRECONDITIONS_UNMET"
    fields = {d["field"] for d in unmet.body["error"]["details"]}
    assert "unassigned_students" in fields and any(f.startswith("groups.") for f in fields)
    assert _class_api(teacher, class_id)["grouping_phase"] == "FORMING"

    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    bodies = _lock_bodies(page, class_id)
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/settings", wait_until="domcontentloaded")
    lock = page.get_by_role("button", name="Chốt lập nhóm", exact=True)

    # 1st round: confirm the normal dialog, then decline the forced one -> nothing is locked.
    lock.click()
    page.get_by_role("dialog").get_by_role("button", name="Chốt lập nhóm", exact=True).click()
    forced = page.get_by_role("dialog")
    expect(forced.get_by_text("Vẫn chốt nhóm khi chưa đủ điều kiện?")).to_be_visible()
    assert len(bodies) == 1 and "force" not in bodies[0]
    forced.get_by_role("button", name="Hủy").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert _class_api(teacher, class_id)["grouping_phase"] == "FORMING"
    assert not any(b.get("force") for b in bodies)

    # 2nd round: confirm both dialogs -> force is sent exactly once, after the explicit confirmation.
    lock.click()
    page.get_by_role("dialog").get_by_role("button", name="Chốt lập nhóm", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Vẫn chốt nhóm").click()
    expect(page.get_by_text("Đã chốt giai đoạn lập nhóm.")).to_be_visible()
    assert [bool(b.get("force")) for b in bodies] == [False, False, True]
    cls = _class_api(teacher, class_id)
    assert cls["grouping_phase"] == "LOCKED" and cls["grouping_locked_at"]
    page.reload(wait_until="domcontentloaded")
    expect(page.get_by_text("Đã chốt", exact=True)).to_be_visible()
    # Locking an already locked class is idempotent.
    again = teacher.write(
        "POST",
        f"/api/classroom/classes/{class_id}/lock-grouping/",
        {"version": cls["version"], "force": True},
    )
    assert again.status == 200


@pytest.mark.case_id("LIFECYCLE_J12")
def test_locked_class_blocks_student_membership_changes_but_teacher_can_adjust(
    browser, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["group_id"]
    s8_id = _user(life, "s8")["id"]
    s8, s2, s3 = _api(life, "s8"), _api(life, "s2"), _api(life, "s3")
    locked_message = "Lớp đã chốt nhóm"

    # Create: the UI offers no way in (button disabled), and the API refuses.
    student = _member_page(browser, vite_base_url, screenshot_dir, life, "s8")
    student.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(student.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible()
    expect(student.get_by_role("button", name="Tạo nhóm mới")).to_be_disabled()
    # Joining by code is still offered; the refusal reaches the student in plain Vietnamese.
    student.get_by_role("button", name="Tham gia nhóm bằng mã").click()
    join = student.get_by_role("dialog", name="Tham gia nhóm bằng mã")
    join.get_by_role("textbox").fill(journey["invite_code"])
    join.get_by_role("button", name="Tham gia").click()
    expect(join.get_by_role("alert")).to_be_visible()
    assert _group_of(s8, class_id) is None
    assert (
        s8.write("POST", "/api/classroom/groups/", {"class_id": class_id, "name": "Muộn"}).label
        == "409 GROUPING_LOCKED"
    )

    # Join with a code issued before the lock, and issue a new code: both refused.
    assert (
        s8.write("POST", "/api/classroom/groups/join/", {"code": journey["invite_code"]}).label
        == "409 GROUPING_LOCKED"
    )
    version = s2.get(f"/api/classroom/groups/{group_id}/").data["source_version"]
    assert (
        s2.write(
            "POST", f"/api/classroom/groups/{group_id}/invite-code/", {"version": version}
        ).label
        == "409 GROUPING_LOCKED"
    )
    student.context.close()

    # A member cannot leave: UI message, still a member after reload.
    member = _member_page(browser, vite_base_url, screenshot_dir, life, "s3")
    member.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    member.get_by_role("button", name="Rời nhóm").click()
    leave = member.get_by_role("dialog")
    leave.get_by_role("textbox").fill("Muốn rời nhóm")
    leave.get_by_role("button", name="Rời nhóm", exact=True).click()
    expect(member.get_by_text(re.compile(locked_message)).first).to_be_visible()
    member.reload(wait_until="domcontentloaded")
    expect(member.get_by_role("heading", name=re.compile("^Thành viên "))).to_be_visible()
    member.context.close()
    assert _group_of(s3, class_id)["id"] == group_id
    leave_api = s3.write(
        "POST", f"/api/classroom/groups/{group_id}/leave/", {"version": version, "reason": "Rời"}
    )
    assert leave_api.label == "409 GROUPING_LOCKED"

    # The teacher can still place a student; the student sees it after logging in again.
    teacher = _api(life, "teacher")
    placed = teacher.write(
        "POST",
        f"/api/classroom/classes/{class_id}/adjust-member/",
        {
            "user_id": s8_id,
            "target_group_id": group_id,
            "reason": "Giảng viên xếp nhóm sau khi chốt",
        },
    )
    assert placed.status == 200, placed.label
    assert _members(teacher, group_id)[s8_id] == "MEMBER"
    again = _member_page(browser, vite_base_url, screenshot_dir, life, "s8")
    again.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(again.get_by_role("heading", name=re.compile("^Thành viên "))).to_be_visible()
    again.context.close()
    # Capacity is enforced for the teacher too (group is now full at 3).
    over = teacher.write(
        "POST",
        f"/api/classroom/classes/{class_id}/adjust-member/",
        {"user_id": _user(life, "s5")["id"], "target_group_id": group_id, "reason": "Vượt sĩ số"},
    )
    assert over.label == "409 GROUP_FULL"
    assert len(_members(teacher, group_id)) == GROUP_MAX


@pytest.mark.case_id("LIFECYCLE_J13")
def test_teacher_unlocks_with_reason_and_students_can_form_groups_again(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    teacher = _api(life, "teacher")
    path = f"/api/classroom/classes/{class_id}/unlock-grouping/"
    version = _class_api(teacher, class_id)["version"]
    assert (
        teacher.write("POST", path, {"version": version}).label == "400 VALIDATION_ERROR"
    )  # reason required
    assert (
        _api(life, "s2").write("POST", path, {"version": version, "reason": "Thử"}).label
        == "403 PERMISSION_DENIED"
    )
    assert (
        _api(life, "teacher_other").write("POST", path, {"version": version, "reason": "Thử"}).label
        == "404 RESOURCE_NOT_FOUND"
    )
    assert (
        teacher.write("POST", path, {"version": version + 5, "reason": "Cũ"}).label
        == "409 VERSION_CONFLICT"
    )
    assert _class_api(teacher, class_id)["grouping_phase"] == "LOCKED"

    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/settings", wait_until="domcontentloaded")
    page.get_by_role("button", name="Mở lại lập nhóm").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Lý do").fill("Cho phép sinh viên còn lại lập nhóm")
    dialog.get_by_role("button", name="Mở lại lập nhóm").click()
    expect(page.get_by_text("Đã mở lại giai đoạn lập nhóm.")).to_be_visible()
    assert _class_api(teacher, class_id)["grouping_phase"] == "FORMING"

    s4 = _member_page(browser, vite_base_url, screenshot_dir, life, "s4")
    s4.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    s4.get_by_role("button", name="Tạo nhóm mới").first.click()
    dialog = s4.get_by_role("dialog", name="Tạo nhóm mới")
    dialog.get_by_label("Tên nhóm").fill(f"Nhóm sau mở khóa {life['tag'].upper()}")
    dialog.get_by_role("button", name=re.compile(r"^Tạo nhóm")).click()
    expect(s4.get_by_role("heading", name="Mã mời nhóm")).to_be_visible()
    s4.context.close()
    journey["s4_group_id"] = _group_of(_api(life, "s4"), class_id)["id"]


# ---------------------------------------------------------------- J14 VERSION_CONFLICT


@pytest.mark.case_id("LIFECYCLE_J14")
def test_stale_class_and_group_edits_are_refused_without_overwriting(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id, group_id = _class_id(journey), journey["s4_group_id"]
    teacher = _api(life, "teacher")

    # Class: the teacher page is open while another session edits the class.
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/settings", wait_until="domcontentloaded")
    form = page.get_by_role("form", name="Sửa thông tin lớp")
    expect(form.get_by_label("Tên lớp")).to_be_visible()
    cls = _class_api(teacher, class_id)
    other_session = teacher.write(
        "PATCH",
        f"/api/classroom/classes/{class_id}/",
        {"version": cls["version"], "name": "Tên từ phiên khác"},
    )
    assert other_session.status == 200
    form.get_by_label("Tên lớp").fill("Tên từ trang cũ")
    form.get_by_role("button", name="Lưu thay đổi").click()
    expect(
        form.get_by_text("Lớp học đã thay đổi, hãy xem lại dữ liệu mới rồi thử lại.")
    ).to_be_visible()
    assert _class_api(teacher, class_id)["name"] == "Tên từ phiên khác"
    # Same stale version straight on the API.
    stale = teacher.write(
        "PATCH",
        f"/api/classroom/classes/{class_id}/",
        {"version": cls["version"], "name": "Ghi đè"},
    )
    assert stale.label == "409 VERSION_CONFLICT"
    page.reload(wait_until="domcontentloaded")
    expect(
        page.get_by_role("form", name="Sửa thông tin lớp").get_by_label("Tên lớp")
    ).to_have_value("Tên từ phiên khác")

    # Group: the leader page is open while the same leader renames the group elsewhere.
    leader = _member_page(browser, vite_base_url, screenshot_dir, life, "s4")
    leader.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(leader.get_by_role("heading", name="Mã mời nhóm")).to_be_visible()
    s4 = _api(life, "s4")
    before = s4.get(f"/api/classroom/groups/{group_id}/").data
    renamed = s4.write(
        "PATCH",
        f"/api/classroom/groups/{group_id}/",
        {"version": before["source_version"], "name": "Tên nhóm mới"},
    )
    assert renamed.status == 200
    leader.get_by_role("button", name=re.compile(r"^(Bật mã mời|Tạo mã mới)$")).click()
    expect(leader.get_by_text("Dữ liệu nhóm đã thay đổi, hãy thử lại.")).to_be_visible()
    leader.context.close()
    after = s4.get(f"/api/classroom/groups/{group_id}/").data
    assert (
        after["source_version"] == renamed.data["source_version"]
    )  # the stale click changed nothing
    stale_group = s4.write(
        "POST",
        f"/api/classroom/groups/{group_id}/invite-code/",
        {"version": before["source_version"]},
    )
    assert stale_group.label == "409 VERSION_CONFLICT"


# ---------------------------------------------------------------- J15 final cross-role check


@pytest.mark.case_id("LIFECYCLE_J15")
def test_teacher_sees_final_state_consistent_with_every_role(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    teacher = _api(life, "teacher")
    groups = teacher.get(f"/api/classroom/classes/{class_id}/groups/")
    assert groups.status == 200, groups.label
    active = {g["id"]: g for g in groups.data if g["status"] == "ACTIVE"}
    assert set(active) == {journey["group_id"], journey["s7_group_id"], journey["s4_group_id"]}

    grouped: set[str] = set()
    for group_id in active:
        grouped |= set(_members(teacher, group_id))
    enrolled = _enrolled_ids(teacher, class_id)
    unassigned = teacher.get(f"/api/classroom/classes/{class_id}/unassigned-students/")
    assert unassigned.status == 200, unassigned.label
    unassigned_ids = {row["user_id"] for row in unassigned.data}
    assert unassigned_ids == enrolled - grouped
    assert {_user(life, k)["id"] for k in ("s1", "s5", "s6")} == unassigned_ids
    assert _class_api(teacher, class_id)["active_group_count"] == len(active)

    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/teams", wait_until="domcontentloaded")
    expect(page.get_by_role("button", name=f"Tất cả nhóm ({len(active)})")).to_be_visible()
    expect(page.get_by_role("link", name=re.compile(r"^Xem chi tiết "))).to_have_count(len(active))
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/students", wait_until="domcontentloaded")
    expect(page.get_by_role("button", name=f"Chưa có nhóm ({len(unassigned_ids)})")).to_be_visible()

    # Other teacher and an unenrolled student cannot see anything of this class.
    other = _api(life, "teacher_other")
    for path in (
        f"/api/classroom/classes/{class_id}/",
        f"/api/classroom/classes/{class_id}/groups/",
        f"/api/classroom/groups/{journey['group_id']}/",
        f"/api/classroom/groups/{journey['group_id']}/topic/",
    ):
        assert other.get(path).label == "404 RESOURCE_NOT_FOUND", path
    late = _api(life, "s_late")
    assert (
        late.get(f"/api/classroom/groups/{journey['group_id']}/members/").label
        == "404 RESOURCE_NOT_FOUND"
    )
    # A student of another group cannot read this group's members.
    assert (
        _api(life, "s4").get(f"/api/classroom/groups/{journey['group_id']}/members/").label
        == "404 RESOURCE_NOT_FOUND"
    )


# ---------------------------------------------------------------- isolated negative scenarios


@pytest.fixture
def fresh_class(life: dict):
    """Own course + class (group size 2..3) with s1..s5 enrolled, so a negative cannot disturb the journey."""
    teacher = _api(life, "teacher")
    tag = life["tag"].upper()

    def make(
        min_size: int = 2,
        max_size: int = 3,
        students: tuple[str, ...] = ("s1", "s2", "s3", "s4", "s5"),
    ) -> str:
        import uuid

        suffix = uuid.uuid4().hex[:6].upper()
        course = teacher.write(
            "POST",
            "/api/classroom/courses/",
            {"code": f"NG{suffix}", "name": f"Môn phủ định {tag}"},
        )
        assert course.status == 201, course.label
        cls = teacher.write(
            "POST",
            "/api/classroom/classes/",
            {
                "course_id": course.data["id"],
                "code": f"NGC{suffix}",
                "name": f"Lớp phủ định {suffix}",
                "term": "2026-2",
                "starts_on": "2026-01-01",
                "ends_on": "2026-12-31",
                "group_min_size": min_size,
                "group_max_size": max_size,
            },
        )
        assert cls.status == 201, cls.label
        if students:
            rows = [
                {
                    "row_number": i + 2,
                    "email": _user(life, k)["email"],
                    "student_id": _user(life, k)["student_id"],
                }
                for i, k in enumerate(students)
            ]
            assert teacher.write(
                "POST", f"/api/classroom/classes/{cls.data['id']}/students/", {"students": rows}
            ).data["summary"]["enrolled"] == len(rows)
        return cls.data["id"]

    return make


@pytest.mark.case_id("LIFECYCLE_N06")
def test_xlsx_numeric_student_number_and_vietnamese_names_reach_the_backend_intact(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, fresh_class
) -> None:
    class_id = fresh_class(students=())
    number = 30_000_000 + int(
        life["tag"], 16
    )  # stored as a numeric cell, like digits typed in Excel
    email = f"so.{life['tag']}@utask.local"
    content = build_xlsx(
        [
            ["Mã số sinh viên", "Email sinh viên", "Họ đệm", "Tên"],
            [number, email, "Nguyễn Thị Ánh", "Tuyết"],
        ]
    )
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    sent: list[dict] = []
    page.on(
        "request",
        lambda r: (
            sent.append(r.post_data_json)
            if r.method == "POST" and r.url.endswith(f"/classes/{class_id}/students/")
            else None
        ),
    )
    _open_import(page, vite_base_url, class_id)
    _upload(page, "so-sinh-vien.xlsx", content, XLSX_MIME)
    page.get_by_role("button", name="Xác nhận nhập (1 dòng)").click()
    expect(page.locator('dl[aria-label="Tóm tắt kết quả"]')).to_be_visible()

    assert sent == [
        {
            "students": [
                {
                    "row_number": 2,
                    "email": email,
                    "student_id": str(number),
                    "first_name": "Tuyết",
                    "last_name": "Nguyễn Thị Ánh",
                }
            ]
        }
    ]
    assert _summary_value(page, "Tài khoản mới") == "1"
    roster = _api(life, "teacher").get(f"/api/classroom/classes/{class_id}/enrollments/").data
    assert [(r["profile"]["student_id"], r["profile"]["display_name"]) for r in roster] == [
        (str(number), "Nguyễn Thị Ánh Tuyết")
    ]
    page.goto(f"{vite_base_url}/teacher/courses/{class_id}/students", wait_until="domcontentloaded")
    expect(page.get_by_text("Nguyễn Thị Ánh Tuyết").first).to_be_visible()


@pytest.mark.case_id("LIFECYCLE_N07")
def test_leader_removes_member_through_ui_and_removed_student_can_rejoin_elsewhere(
    browser, page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, fresh_class
) -> None:
    class_id = fresh_class()
    s1, s2 = _api(life, "s1"), _api(life, "s2")
    group = _create_group_api(s1, class_id, "Nhóm loại thành viên")
    code = s1.write(
        "POST",
        f"/api/classroom/groups/{group['id']}/invite-code/",
        {"version": group["source_version"]},
    ).data["code"]
    assert s2.write("POST", "/api/classroom/groups/join/", {"code": code}).status == 201
    s2_name = next(
        m["profile"]["display_name"]
        for m in s1.get(f"/api/classroom/groups/{group['id']}/members/").data
        if m["user_id"] == _user(life, "s2")["id"]
    )

    _login(page, vite_base_url, screenshot_dir, life, "s1")
    page.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    row = page.get_by_role("row").filter(has_text=s2_name)
    row.get_by_role("button", name="Loại", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("textbox").fill("Không đóng góp cho nhóm")
    dialog.get_by_role("button", name="Loại khỏi nhóm").click()
    expect(page.get_by_text("Đã loại thành viên khỏi nhóm.")).to_be_visible()
    assert _members(s1, group["id"]) == {_user(life, "s1")["id"]: "LEADER"}
    assert _group_of(s2, class_id) is None

    removed = _member_page(browser, vite_base_url, screenshot_dir, life, "s2")
    removed.goto(f"{vite_base_url}/courses/{class_id}/team", wait_until="domcontentloaded")
    expect(removed.get_by_role("heading", name="Thành lập Nhóm Đồ án")).to_be_visible()
    removed.context.close()
    # Removed with history kept: the student may start or join another group.
    assert (
        _create_group_api(s2, class_id, "Nhóm của người được loại")["leader_id"]
        == _user(life, "s2")["id"]
    )


def _assert_import_page_still_usable(page: Page) -> None:
    """The reading state is over and a valid file can still be chosen: the tab did not freeze."""
    expect(page.get_by_text("Đang đọc file…")).to_have_count(0)
    _upload(page, "hop-le.xlsx", _valid_xlsx_bytes(), XLSX_MIME)
    expect(page.get_by_role("button", name="Xác nhận nhập (1 dòng)")).to_be_visible()


@pytest.mark.case_id("LIFECYCLE_J03_TRUNCATED_XLSX")
def test_truncated_xlsx_shows_a_readable_error_instead_of_staying_in_reading_state(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    enrolled_before = _class_api(_api(life, "teacher"), class_id)["enrolled_count"]
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    sent: list[str] = []
    page.on(
        "request",
        lambda r: sent.append(r.url) if r.method == "POST" and "/students/" in r.url else None,
    )
    _open_import(page, vite_base_url, class_id)
    for cut in (120, 300, 800):
        _upload(page, "cat-dut.xlsx", _valid_xlsx_bytes()[:cut], XLSX_MIME)
        expect(page.get_by_text("Không đọc được file Excel").first).to_be_visible(timeout=5_000)
        expect(page.get_by_role("button", name=re.compile(r"Xác nhận nhập"))).to_have_count(0)
    _assert_import_page_still_usable(page)
    assert sent == []
    assert _class_api(_api(life, "teacher"), class_id)["enrolled_count"] == enrolled_before


@pytest.mark.case_id("LIFECYCLE_J03_HOSTILE_XLSX")
def test_xlsx_with_unterminated_deflate_stream_is_stopped_without_freezing_the_page(
    page: Page, vite_base_url: str, screenshot_dir: Path, life: dict, journey: dict
) -> None:
    class_id = _class_id(journey)
    enrolled_before = _class_api(_api(life, "teacher"), class_id)["enrolled_count"]
    _login(page, vite_base_url, screenshot_dir, life, "teacher")
    sent: list[str] = []
    page.on(
        "request",
        lambda r: sent.append(r.url) if r.method == "POST" and "/students/" in r.url else None,
    )
    _open_import(page, vite_base_url, class_id)
    # The zip container is consistent, so only the isolated parser (worker + deadline) can stop it.
    _upload(page, "luong-nen-hong.xlsx", build_xlsx_with_unterminated_deflate_stream(), XLSX_MIME)
    # The page keeps answering while the parser runs: the reading state is shown, then replaced by the error.
    expect(page.get_by_text("Đang đọc file…")).to_be_visible(timeout=5_000)
    expect(page.get_by_text("mất quá lâu nên đã bị dừng")).to_be_visible(timeout=20_000)
    _assert_import_page_still_usable(page)
    assert sent == []
    assert _class_api(_api(life, "teacher"), class_id)["enrolled_count"] == enrolled_before
