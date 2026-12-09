"""Static security contract tests for Nginx Gateway and CI pipelines (SEC-02, SEC-05)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class GatewayAndCISecurityTests(unittest.TestCase):
    def setUp(self):
        raw_nginx = (ROOT / "infra/nginx/nginx.conf").read_text(encoding="utf-8")
        self.nginx = re.sub(r"#.*", "", raw_nginx)

    def test_internal_endpoints_are_blocked_with_404_before_public_proxies(self):
        """TC_SEC02_013, TC_SEC02_014: Core & AI internal routes return 404 from gateway."""
        internal_routes = [
            ("/api/auth/api/v1/internal", "/api/auth/"),
            ("/api/work/api/v1/internal", "/api/work/"),
            ("/api/classroom/internal", "/api/classroom/"),
            ("/api/ai/v1/internal", "/api/ai/"),
        ]
        for internal_prefix, public_prefix in internal_routes:
            with self.subTest(internal_prefix=internal_prefix):
                exact_block = re.search(
                    rf"location\s*=\s*{re.escape(internal_prefix)}\s*\{{[^}}]*return\s+404;",
                    self.nginx,
                )
                prefix_block = re.search(
                    rf"location\s*\^~\s*{re.escape(internal_prefix)}/\s*\{{[^}}]*return\s+404;",
                    self.nginx,
                )
                public_loc = re.search(rf"location\s+{re.escape(public_prefix)}\s*\{{", self.nginx)
                self.assertIsNotNone(exact_block)
                self.assertIsNotNone(prefix_block)
                self.assertIsNotNone(public_loc)
                self.assertLess(exact_block.start(), public_loc.start())
                self.assertLess(prefix_block.start(), public_loc.start())

    def test_cors_map_allows_expected_origins_and_rejects_spoofed_origins(self):
        """TC_SEC05_001, TC_SEC05_002: Verify Nginx CORS map positive and negative patterns."""
        map_section = self.nginx.split('map "$host|$http_origin" $cors_origin {', 1)[1]
        map_body = map_section.split("}", 1)[0]

        self.assertIn('default "";', map_body)
        self.assertIn('"utask-api.u-code.dev|https://utask.u-code.dev" $http_origin;', map_body)

        local_regex_match = re.search(r'"~([^"]+)"\s+\$2;', map_body)
        self.assertIsNotNone(local_regex_match)
        local_pattern = re.compile(local_regex_match.group(1))

        # Positive matches (TC_SEC05_001)
        self.assertIsNotNone(local_pattern.match("localhost|http://localhost:5174"))
        self.assertIsNotNone(local_pattern.match("127.0.0.1|http://127.0.0.1:5173"))

        # Negative / spoofed origins (TC_SEC05_002)
        for bad_pair in (
            "localhost|https://evil.example",
            "localhost|http://localhost.evil.com",
            "utask-api.u-code.dev|https://utask.u-code.dev.evil.com",
            "localhost|null",
            "127.0.0.1|http://127.0.0.1.evil.com:5174",
        ):
            with self.subTest(bad_pair=bad_pair):
                self.assertIsNone(local_pattern.match(bad_pair))
                self.assertNotIn(f'"{bad_pair}"', map_body)

        self.assertIn("add_header Access-Control-Allow-Origin $cors_origin always;", self.nginx)
        self.assertIn('add_header Access-Control-Allow-Credentials "true" always;', self.nginx)
        self.assertIn('add_header Vary "Origin" always;', self.nginx)

    def test_proxy_overwrites_forged_forwarding_headers(self):
        """TC_SEC05_003: Proxy overwrites X-Real-IP and X-Forwarded-For with $remote_addr."""
        self.assertIn("real_ip_header CF-Connecting-IP;", self.nginx)
        self.assertIn("real_ip_recursive off;", self.nginx)
        self.assertIn("proxy_set_header X-Real-IP $remote_addr;", self.nginx)
        self.assertIn("proxy_set_header X-Forwarded-For $remote_addr;", self.nginx)
        self.assertNotIn("$proxy_add_x_forwarded_for", self.nginx)

    def test_ci_workflows_automate_nginx_compose_and_sonarqube_checks(self):
        """TC_SEC05_013: CI automates nginx -t, docker compose config, and SonarQube Cloud scan."""
        ci_yml = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        sonar_yml = (ROOT / ".github/workflows/sonarqube.yml").read_text(encoding="utf-8")
        self.assertIn("nginx -t", ci_yml)
        self.assertIn("docker compose config --quiet", ci_yml)
        self.assertIn("SonarSource/sonarqube-scan-action", sonar_yml)
