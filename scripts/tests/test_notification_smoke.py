"""Small helper tests; the smoke runner itself is verified against real services."""

import base64
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from jsonschema import Draft202012Validator, FormatChecker

from scripts.smoke_notification_service import (
    OTP_FIXTURE_CODE,
    account_email_request,
    wait_for,
)


class NotificationSmokeHelperTests(unittest.TestCase):
    def test_account_email_fixtures_match_canonical_request_contract(self):
        schema_path = (
            Path(__file__).resolve().parents[2]
            / "contracts/events/notification.email.requested.v1.json"
        )
        validator = Draft202012Validator(
            json.loads(schema_path.read_text()), format_checker=FormatChecker()
        )
        for template_key in ("login_alert", "otp"):
            with self.subTest(template_key=template_key):
                envelope = account_email_request(
                    template_key, str(uuid4()), os.urandom(32)
                )
                validator.validate(envelope)
                self.assertEqual(envelope["producer"], "identity-service")
                if template_key == "login_alert":
                    self.assertIsNone(envelope["data"]["secret"])

    def test_otp_fixture_binds_ciphertext_to_request_and_template(self):
        key = os.urandom(32)
        envelope = account_email_request("otp", str(uuid4()), key)
        data = envelope["data"]
        secret = data["secret"]
        aad_values = [
            envelope["event_id"],
            envelope["event_type"],
            data["user_id"],
            data["expires_at"],
            data["template_key"],
            data["template_version"],
        ]
        nonce = base64.b64decode(secret["nonce"], validate=True)
        ciphertext = base64.b64decode(secret["ciphertext"], validate=True)
        plain = AESGCM(key).decrypt(
            nonce, ciphertext, json.dumps(aad_values, separators=(",", ":")).encode()
        )
        self.assertEqual(json.loads(plain), {"code": OTP_FIXTURE_CODE})
        self.assertNotIn(OTP_FIXTURE_CODE, json.dumps(envelope))
        aad_values[-2] = "password_reset"
        with self.assertRaises(InvalidTag):
            AESGCM(key).decrypt(
                nonce,
                ciphertext,
                json.dumps(aad_values, separators=(",", ":")).encode(),
            )

    def test_wait_returns_success_after_transient_failure(self):
        with patch("scripts.smoke_notification_service.time.sleep"):
            answers = iter([OSError("not ready"), False, "ready"])

            def check():
                answer = next(answers)
                if isinstance(answer, OSError):
                    raise answer
                return answer

            self.assertEqual(wait_for(check, "fixture"), "ready")

    def test_wait_timeout_names_failed_dependency(self):
        with self.assertRaisesRegex(RuntimeError, "Timed out: fixture"):
            wait_for(lambda: False, "fixture", seconds=0)

    def test_wait_propagates_programming_errors(self):
        with self.assertRaises(KeyError):
            wait_for(lambda: {}["missing"], "fixture")
