"""Versioned email rendering; no transport, persistence, or domain authorization."""

from collections.abc import Mapping
from urllib.parse import urlsplit

from django.template.loader import render_to_string
from django.utils.dateparse import parse_datetime

_SUBJECTS = {
    "password_reset": "Đặt lại mật khẩu UTask",
    "activation": "Kích hoạt tài khoản UTask",
    "student_activation": "Kích hoạt tài khoản sinh viên UTask",
    "student_account_created": "Thông tin tài khoản sinh viên UTask",
    "login_alert": "Thông báo đăng nhập UTask",
    "otp": "Mã xác thực UTask",
    "deadline": "Nhắc hạn công việc trên UTask",
    "assignment": "Bạn được giao công việc trên UTask",
    "mention": "Bạn được nhắc đến trên UTask",
    "feedback": "Bạn có phản hồi mới trên UTask",
    "deadletter_digest": "Tổng hợp sự kiện cần xử lý trên UTask",
}
_ACCOUNT_TEMPLATES = {"password_reset", "activation", "student_activation"}
_WORK_TEMPLATES = {"deadline", "assignment", "mention", "feedback"}


def _text(context, field, *, multiline=False):
    value = context.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"invalid_email_context:{field}")
    if any(ord(char) < 32 and not (multiline and char in "\n\t") for char in value):
        raise ValueError(f"invalid_email_context:{field}")
    if "\x7f" in value or (not multiline and any(c in value for c in "\u2028\u2029")):
        raise ValueError(f"invalid_email_context:{field}")
    return value


def _timestamp(context, field):
    value = _text(context, field)
    try:
        parsed = parse_datetime(value)
    except ValueError as exc:
        raise ValueError(f"invalid_email_context:{field}") from exc
    if parsed is None or parsed.tzinfo is None:
        raise ValueError(f"invalid_email_context:{field}")
    return value


def _url(context, *, required):
    if "url" not in context:
        raise ValueError("invalid_email_context:url")
    value = context["url"]
    if value is None and not required:
        return None
    value = _text(context, "url")
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme in {"http", "https"}
            and parsed.hostname
            and parsed.username is None
            and parsed.password is None
            and not any(char.isspace() for char in value)
        )
        # Accessing port also rejects malformed/non-numeric/out-of-range ports.
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("invalid_email_context:url") from exc
    if not valid:
        raise ValueError("invalid_email_context:url")
    return value


def render_email(template_key, context, version=1):
    """Return subject, plaintext, and escaped HTML for a supported email kind.

    Context must contain the fields required by the chosen kind. ISO timestamps
    include a UTC offset; rendering does not decide whether a message may be sent.
    Unknown context fields are ignored and never passed to Django templates.
    """
    if type(version) is not int or version != 1:
        raise ValueError("unsupported_email_template_version")
    if not isinstance(template_key, str) or template_key not in _SUBJECTS:
        raise ValueError("unsupported_email_template")
    if not isinstance(context, Mapping):
        raise ValueError("invalid_email_context")

    values = {"subject": _SUBJECTS[template_key]}
    if template_key in _ACCOUNT_TEMPLATES | _WORK_TEMPLATES:
        values.update(
            title=_text(context, "title"),
            body=_text(context, "body", multiline=True),
            url=_url(context, required=template_key in _ACCOUNT_TEMPLATES),
        )
        if template_key in _ACCOUNT_TEMPLATES and context.get("expires_at") is not None:
            values["expires_at"] = _timestamp(context, "expires_at")
    elif template_key == "student_account_created":
        values.update(email=_text(context, "email"), url=_url(context, required=True))
    elif template_key == "login_alert":
        values.update(
            logged_in_at=_timestamp(context, "logged_in_at"),
            ip_address=_text(context, "ip_address"),
            device_name=_text(context, "device_name"),
        )
    elif template_key == "otp":
        values.update(
            code=_text(context, "code"),
            purpose=_text(context, "purpose"),
            expires_at=_timestamp(context, "expires_at"),
        )
    elif template_key == "deadletter_digest":
        values.update(
            service=_text(context, "service"),
            error_code=_text(context, "error_code"),
            first_seen=_timestamp(context, "first_seen"),
            last_seen=_timestamp(context, "last_seen"),
        )
        count = context.get("count")
        references = context.get("references")
        if type(count) is not int or count < 1:
            raise ValueError("invalid_email_context:count")
        if not isinstance(references, list):
            raise ValueError("invalid_email_context:references")
        values["count"] = count
        values["references"] = [_text({"reference": ref}, "reference") for ref in references]
        if parse_datetime(values["last_seen"]) < parse_datetime(values["first_seen"]):
            raise ValueError("invalid_email_context:last_seen")
    if context.get("display_name") is not None:
        values["display_name"] = _text(context, "display_name")

    prefix = f"mail/v{version}/{template_key}"
    return (
        values["subject"],
        render_to_string(f"{prefix}.txt", values).strip() + "\n",
        render_to_string(f"{prefix}.html", values),
    )
