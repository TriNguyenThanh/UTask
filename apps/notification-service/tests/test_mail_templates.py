from copy import deepcopy
from html import unescape

import pytest
from django.utils.safestring import mark_safe

from notifications.mail_templates import render_email

pytestmark = pytest.mark.unit

URL = "https://utask.example/auth/reset?uid=user&token=secret%2Bvalue"
TIMESTAMP = "2026-12-07T10:30:00+07:00"
LINK_CONTEXT = {"title": "Nội dung UTask", "body": "Dòng một\nDòng hai", "url": URL}
CONTEXTS = {
    **{
        key: dict(LINK_CONTEXT)
        for key in (
            "password_reset",
            "activation",
            "student_activation",
            "deadline",
            "assignment",
            "mention",
            "feedback",
        )
    },
    "login_alert": {
        "logged_in_at": TIMESTAMP,
        "ip_address": "192.0.2.5",
        "device_name": "Firefox trên Linux",
    },
    "otp": {"code": "039271", "purpose": "Xác nhận email", "expires_at": TIMESTAMP},
    "deadletter_digest": {
        "service": "notification-service",
        "error_code": "invalid_secret",
        "count": 2,
        "first_seen": "2026-12-07T09:30:00+07:00",
        "last_seen": TIMESTAMP,
        "references": ["event-123", "event-456"],
    },
}


@pytest.mark.parametrize("key", CONTEXTS)
def test_each_template_renders_complete_vietnamese_alternatives(key):
    context = deepcopy(CONTEXTS[key])
    subject, text, html = render_email(key, context)
    assert subject in text
    assert subject in html
    assert "Xin chào bạn," in text
    assert '<html lang="vi">' in html
    assert 'name="viewport"' in html
    assert "Đây là email tự động từ UTask" in text
    assert "Đây là email tự động từ UTask" in html
    assert "{{" not in text + html
    assert "{%" not in text + html
    assert context == CONTEXTS[key]
    for field, value in context.items():
        if isinstance(value, str):
            assert value in text
            assert value in unescape(html.replace("<br>", "\n"))
        elif field == "references":
            assert all(reference in text and reference in html for reference in value)


def test_template_kinds_have_distinct_subjects_and_body_content():
    rendered = [render_email(key, context) for key, context in CONTEXTS.items()]
    assert len({subject for subject, _, _ in rendered}) == len(CONTEXTS)
    assert len({text.split("Xin chào bạn,")[1] for _, text, _ in rendered}) == len(CONTEXTS)


@pytest.mark.parametrize(
    ("key", "field"),
    [(key, field) for key, context in CONTEXTS.items() for field in context],
)
def test_missing_required_context_is_rejected(key, field):
    context = dict(CONTEXTS[key])
    del context[field]
    with pytest.raises(ValueError, match="invalid_email_context"):
        render_email(key, context)


@pytest.mark.parametrize("key", CONTEXTS)
def test_untrusted_html_is_escaped_even_for_previously_marked_safe_values(key):
    context = deepcopy(CONTEXTS[key])
    payload = mark_safe('<script>alert("x")</script><img src=x onerror=alert(1)>')
    context["display_name"] = payload
    for field in ("title", "body", "device_name", "ip_address", "purpose", "code", "service"):
        if field in context:
            context[field] = payload
    if "references" in context:
        context["references"] = [payload]
    _, text, html = render_email(key, context)
    assert payload in text
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html


@pytest.mark.parametrize("key", [key for key in CONTEXTS if "url" in CONTEXTS[key]])
def test_plaintext_links_keep_query_separator_and_match_html_destination(key):
    _, text, html = render_email(key, CONTEXTS[key])
    assert URL in text
    assert "&amp;" not in text
    assert 'href="' + URL.replace("&", "&amp;") + '"' in html


@pytest.mark.parametrize("version", [0, 2, "1", None, True, 1.0])
def test_unsupported_template_version_is_rejected(version):
    with pytest.raises(ValueError, match="unsupported_email_template_version"):
        render_email("otp", CONTEXTS["otp"], version=version)


@pytest.mark.parametrize("key", ["other", "../notification", "", None, []])
def test_unknown_template_key_is_rejected(key):
    with pytest.raises(ValueError, match="unsupported_email_template"):
        render_email(key, {})


@pytest.mark.parametrize("context", [None, [], "content", 1])
def test_non_mapping_context_is_rejected(context):
    with pytest.raises(ValueError, match="invalid_email_context"):
        render_email("otp", context)


@pytest.mark.parametrize(
    ("key", "field", "value"),
    [
        ("assignment", "title", "Công việc\r\nBcc: attacker@example.test"),
        ("assignment", "title", "Công việc\nBcc: attacker@example.test"),
        ("assignment", "title", "Công việc\u2028Bcc: attacker@example.test"),
        ("activation", "url", "javascript:alert(1)"),
        ("activation", "url", "//utask.example/path"),
        ("activation", "url", "https://user:password@utask.example/path"),
        ("activation", "url", "https://utask.example:invalid/path"),
        ("activation", "url", "https://utask.example/path\nBcc:someone"),
        ("activation", "url", None),
        ("activation", "body", 123),
        ("activation", "expires_at", "tomorrow"),
        ("otp", "expires_at", "2026-02-30T10:00:00Z"),
        ("otp", "expires_at", "2026-12-07T10:00:00"),
        ("otp", "code", ""),
        ("otp", "purpose", "   "),
        ("login_alert", "device_name", None),
        ("login_alert", "logged_in_at", "2026-12-07"),
        ("deadletter_digest", "count", True),
        ("deadletter_digest", "count", 0),
        ("deadletter_digest", "count", "2"),
        ("deadletter_digest", "references", "event-123"),
        ("deadletter_digest", "references", [1]),
        ("deadletter_digest", "references", [""]),
        ("deadletter_digest", "last_seen", "2026-12-06T10:30:00+07:00"),
    ],
)
def test_invalid_context_is_rejected_before_rendering(key, field, value):
    context = {**CONTEXTS[key], field: value}
    with pytest.raises(ValueError, match="invalid_email_context"):
        render_email(key, context)


@pytest.mark.parametrize("key", ["password_reset", "activation", "student_activation"])
def test_account_template_displays_optional_expiry_and_safety_guidance(key):
    _, text, html = render_email(key, {**CONTEXTS[key], "expires_at": TIMESTAMP})
    assert TIMESTAMP in text and TIMESTAMP in html
    assert "Không chia sẻ liên kết với người khác" in text


@pytest.mark.parametrize("key", ["assignment", "deadline", "mention", "feedback"])
def test_work_template_without_target_omits_action_link(key):
    _, text, html = render_email(key, {**CONTEXTS[key], "url": None})
    assert "href=" not in html
    assert "None" not in text + html


def test_url_quotes_cannot_inject_html_attributes():
    url = 'https://utask.example/?value="onmouseover="alert(1)&second=yes'
    _, text, html = render_email("assignment", {**LINK_CONTEXT, "url": url})
    assert url in text
    assert "&quot;onmouseover=&quot;alert(1)&amp;second=yes" in html
    assert 'href="https://utask.example/?value="' not in html


def test_digest_with_no_references_has_explicit_empty_message():
    _, text, html = render_email(
        "deadletter_digest", {**CONTEXTS["deadletter_digest"], "references": []}
    )
    assert "Không có mã tham chiếu." in text
    assert "Không có mã tham chiếu." in html


def test_arbitrary_context_fields_do_not_override_template_subject():
    injected = "Giả mạo\r\nBcc: attacker@example.test"
    subject, text, html = render_email("otp", {**CONTEXTS["otp"], "subject": injected})
    assert subject == "Mã xác thực UTask"
    assert injected not in text + html
