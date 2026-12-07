"""Check the legacy domain smoke's host boundary without starting its stack."""

import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.smoke_notification_domains import account_password, loopback_endpoint, main


class NotificationDomainEndpointTests(unittest.TestCase):
    def test_endpoint_accepts_docker_loopback_publications(self):
        for address in ("127.0.0.1:49152", "[::1]:49152", "127.0.0.2:49152\n"):
            with self.subTest(address=address):
                self.assertEqual(loopback_endpoint(address), "http://" + address.strip())

    def test_endpoint_rejects_non_loopback_or_malformed_publications(self):
        for address in (
            "0.0.0.0:49152",
            "[::]:49152",
            "192.0.2.1:49152",
            "example.test:49152",
            "localhost:49152",
            "127.0.0.1",
            "127.0.0.1:0",
            "127.0.0.1:65536",
            "127.0.0.1:abc",
            "user:password@127.0.0.1:49152",
            "127.0.0.1:49152/path",
            "127.0.0.1:49152?query",
            "127.0.0.1:49152#fragment",
            "127.0.0.1:49152\n127.0.0.1:49153",
            "",
        ):
            with self.subTest(address=address), self.assertRaises(ValueError):
                loopback_endpoint(address)


class NotificationDomainCredentialTests(unittest.TestCase):
    def test_account_password_retains_entropy_and_guarantees_all_character_groups(self):
        with patch(
            "scripts.smoke_notification_domains.secrets.token_urlsafe", return_value="x" * 43
        ):
            password = account_password()
        self.assertTrue(password.startswith("x" * 43))
        for group in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"):
            self.assertRegex(password, group)

    def test_smtp_password_is_generated_for_each_isolated_stack(self):
        passwords = []

        def stop_after_reading_configuration(args, **_kwargs):
            env_file = Path(args[args.index("--env-file") + 1])
            lines = env_file.read_text(encoding="utf-8").splitlines()
            value = next(
                line.split("=", 1)[1].strip("'")
                for line in reversed(lines)
                if line.startswith("NOTIFICATION_SMTP_PASSWORD=")
            )
            passwords.append(value)
            raise RuntimeError("Stopped before starting Docker")

        with (
            patch("scripts.smoke_notification_domains.certificates"),
            patch(
                "scripts.smoke_notification_domains.subprocess.run",
                side_effect=stop_after_reading_configuration,
            ),
        ):
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "Stopped before starting Docker"):
                    main()
        self.assertTrue(all(len(password) >= 32 for password in passwords))
        self.assertNotEqual(passwords[0], passwords[1])
