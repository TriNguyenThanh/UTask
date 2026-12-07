"""Validation and decryption of trusted, versioned account email requests."""

import base64
import json

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime


def validate_request(envelope):
    data = envelope["data"]
    expiry = parse_datetime(data["expires_at"])
    if expiry is None or timezone.is_naive(expiry):
        raise ValueError("Invalid expiry")
    secret = data["secret"]
    if data["template_key"] in {"login_alert", "student_account_created"}:
        if secret is not None:
            raise ValueError("Unexpected encrypted secret")
        if data["template_key"] == "student_account_created" and data["context"] != {}:
            raise ValueError("Unexpected account context")
        return
    if secret is None:
        if expiry > timezone.now():
            raise ValueError("Missing encrypted secret")
        return
    if secret["expires_at"] != data["expires_at"]:
        raise ValueError("Invalid secret expiry")
    if len(base64.b64decode(secret["nonce"], validate=True)) != 12 or not (
        16 <= len(base64.b64decode(secret["ciphertext"], validate=True)) <= 65536
    ):
        raise ValueError("Invalid encrypted secret")


def decrypt_request(envelope):
    """Bind a secret to its template as well as its event, user and expiration."""
    data = envelope["data"]
    secret = data["secret"]
    keys = settings.NOTIFICATION_MAIL_KEYS
    if isinstance(keys, str):
        keys = json.loads(keys)
    key = base64.b64decode(keys[secret["key_id"]], validate=True)
    nonce = base64.b64decode(secret["nonce"], validate=True)
    if len(key) != 32 or len(nonce) != 12:
        raise ValueError("Invalid encryption key")
    aad = json.dumps(
        [
            envelope["event_id"],
            envelope["event_type"],
            data["user_id"],
            data["expires_at"],
            data["template_key"],
            data["template_version"],
        ],
        separators=(",", ":"),
    ).encode()
    plain = json.loads(
        AESGCM(key).decrypt(nonce, base64.b64decode(secret["ciphertext"], validate=True), aad)
    )
    if not isinstance(plain, dict):
        raise ValueError("Invalid secret content")
    return plain
