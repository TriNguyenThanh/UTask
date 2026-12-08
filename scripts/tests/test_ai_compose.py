"""Verify chat API deployment wiring without the retired request pipeline."""

import fnmatch
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from scripts.discover_services import load_compose_services

ROOT = Path(__file__).resolve().parents[2]
ROOT_TOPOLOGIES = ("docker-compose.yml", "docker-compose.staging.yml")


class AIComposeTests(unittest.TestCase):
    def test_chat_api_has_database_and_no_retired_processes(self):
        for filename in ROOT_TOPOLOGIES:
            with self.subTest(compose=filename):
                services = load_compose_services(ROOT / filename)
                api = services["ai-service"]
                self.assertEqual(api["profiles"], ["ai-service"])
                self.assertTrue(api["init"])
                self.assertEqual(api["restart"], "unless-stopped")
                self.assertEqual(api["env_file"], ["./infra/env/ai-service.env"])
                self.assertNotIn("environment", api)
                self.assertEqual(set(api["depends_on"]), {"postgres"})
                self.assertEqual(
                    api["depends_on"]["postgres"]["condition"], "service_healthy"
                )
                self.assertIn("healthcheck", api)
                for name in ("ai-worker", "ai-dispatcher", "ai-beat", "ai-migrate"):
                    self.assertNotIn(name, services)
                self.assertIn(
                    "postgres_data:/var/lib/postgresql/data",
                    services["postgres"]["volumes"],
                )
        standalone = load_compose_services(ROOT / "apps/ai-service/compose.yaml")
        self.assertEqual(set(standalone), {"api", "database"})
        self.assertEqual(set(standalone["api"]["depends_on"]), {"database"})

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose is unavailable")
    def test_chat_config_secrets_and_overrides_reach_api(self):
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(
                ("AI_", "IDENTITY_", "COMPOSE_", "UTASK_", "POSTGRES_", "KAFKA_", "NOTIFICATION_")
            )
            and key != "MOCK_TEST"
        }
        env.update(UTASK_IMAGE_PREFIX="test/utask", UTASK_IMAGE_TAG="test")
        for filename in ROOT_TOPOLOGIES:
            for overrides in (
                {},
                {
                    "AI_ENVIRONMENT": "test",
                    "MOCK_TEST": "true",
                    "AI_MODEL": "fixture-model",
                    "AI_LLM_API_BASE": "https://llm.example.invalid/v1",
                    "AI_LLM_API_KEY": "fixture-llm-key",
                    "AI_IDENTITY_SERVICE_KEY": "fixture-identity-key",
                    "AI_WORK_SERVICE_KEY": "fixture-work-key-for-chat-at-least-32-characters",
                    "AI_JWT_ISSUER": "https://issuer.example.invalid",
                    "AI_JWT_AUDIENCE": "fixture-audience",
                    "AI_DATABASE_URL": "postgresql+psycopg://fixture:fixture@database.invalid/chat",
                    "AI_WORKFLOW_TIMEOUT_SECONDS": "900",
                    "AI_CHAT_INPUT_TTL_SECONDS": "900",
                    "AI_REQUESTS_PER_MINUTE": "35",
                    "AI_MAX_ACTIVE_REQUESTS_PER_USER": "5",
                    "AI_MAX_MODEL_CALLS": "25",
                    "AI_MAX_CONTEXT_TOOL_CALLS": "30",
                    "AI_MAX_OUTPUT_TOKENS": "48000",
                    "AI_MAX_REVISIONS": "4",
                    "AI_MAX_CONTEXT_BYTES": "2097152",
                    "AI_CHAT_MAX_HISTORY_MESSAGES": "120",
                    "AI_CHAT_MAX_HISTORY_CHARACTERS": "300000",
                    "AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS": "150",
                    "NOTIFICATION_REQUESTS_ENABLED": "true",
                    "NOTIFICATION_REQUESTS_TOPIC": "fixture.notification.requests",
                    "KAFKA_BOOTSTRAP_SERVERS": "broker.example.invalid:9093",
                    "KAFKA_SECURITY_PROTOCOL": "SASL_SSL",
                    "KAFKA_SASL_MECHANISM": "SCRAM-SHA-256",
                    "KAFKA_SASL_USERNAME": "fixture-ai-kafka-user",
                    "KAFKA_SASL_PASSWORD": "fixture-ai-kafka-password",
                    "KAFKA_SSL_CA_LOCATION": "/run/kafka-certificates/ca.pem",
                },
            ):
                with self.subTest(compose=filename, overrides=bool(overrides)):
                    result = subprocess.run(
                        [
                            "docker",
                            "compose",
                            "--env-file",
                            ".env.example",
                            "-f",
                            filename,
                            "--profile",
                            "ai-service",
                            "config",
                            "--format",
                            "json",
                        ],
                        cwd=ROOT,
                        env={**env, **overrides},
                        capture_output=True,
                        check=False,
                        text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    services = json.loads(result.stdout)["services"]
                    runtime = services["ai-service"]["environment"]
                    for key, value in overrides.items():
                        self.assertEqual(runtime[key], value)
                    self.assertEqual(
                        runtime["AI_WORK_SERVICE_KEY"],
                        services["core-service"]["environment"]["AI_WORK_SERVICE_KEY"],
                    )
                    if not overrides:
                        self.assertEqual(runtime["NOTIFICATION_REQUESTS_ENABLED"], "false")
                        self.assertEqual(
                            runtime["NOTIFICATION_REQUESTS_TOPIC"],
                            "utask.notification.requests",
                        )
                    self.assertTrue(
                        any(
                            mount.get("target") == "/run/kafka-certificates"
                            and mount.get("read_only") is True
                            for mount in services["ai-service"].get("volumes", [])
                            if isinstance(mount, dict)
                        )
                    )
                    for key in (
                        "AI_BROKER_URL",
                        "AI_REQUESTS_ENABLED",
                        "AI_CHAT_ENABLED",
                        "AI_WORK_SERVICE_AUTH_ENABLED",
                        "AI_WORKER_CONCURRENCY",
                        "AI_INTEGRATION_SERVICE_KEY",
                    ):
                        self.assertNotIn(key, runtime)
                    self.assertTrue(runtime["AI_DATABASE_URL"])

    @unittest.skipUnless(shutil.which("docker"), "Docker Compose is unavailable")
    def test_missing_database_url_fails_before_startup(self):
        example = (ROOT / ".env.example").read_text()
        example = "\n".join(
            line
            for line in example.splitlines()
            if not line.startswith("AI_DATABASE_URL=")
        )
        env = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("AI_", "COMPOSE_", "UTASK_", "POSTGRES_"))
        }
        env.update(UTASK_IMAGE_PREFIX="test/utask", UTASK_IMAGE_TAG="test")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chat.env"
            path.write_text(example)
            for filename in (*ROOT_TOPOLOGIES, "apps/ai-service/compose.yaml"):
                result = subprocess.run(
                    [
                        "docker",
                        "compose",
                        "--env-file",
                        str(path),
                        "-f",
                        filename,
                        "--profile",
                        "ai-service",
                        "config",
                        "--quiet",
                    ],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    check=False,
                    text=True,
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("AI_DATABASE_URL", result.stderr)

    def test_security_keys_remain_mapped_without_pipeline_flags(self):
        mapping = (ROOT / "infra/env/ai-service.env").read_text()
        for key in ("AI_WORK_SERVICE_KEY", "AI_IDENTITY_SERVICE_KEY", "AI_LLM_API_KEY"):
            self.assertIn(f"{key}=${{{key}:-}}", mapping)
        for key in (
            "AI_WORKFLOW_TIMEOUT_SECONDS",
            "AI_CHAT_INPUT_TTL_SECONDS",
            "AI_REQUESTS_PER_MINUTE",
            "AI_MAX_ACTIVE_REQUESTS_PER_USER",
            "AI_MAX_MODEL_CALLS",
            "AI_MAX_CONTEXT_TOOL_CALLS",
            "AI_MAX_OUTPUT_TOKENS",
            "AI_MAX_REVISIONS",
            "AI_MAX_CONTEXT_BYTES",
            "AI_CHAT_MAX_HISTORY_MESSAGES",
            "AI_CHAT_MAX_HISTORY_CHARACTERS",
            "AI_CHAT_VALIDATION_MAX_CONTEXT_CALLS",
        ):
            self.assertIn(f"{key}=${{{key}:-", mapping)
        self.assertIn("MOCK_TEST=${MOCK_TEST:-false}", mapping)
        for key in (
            "KAFKA_BOOTSTRAP_SERVERS",
            "KAFKA_SECURITY_PROTOCOL",
            "KAFKA_SASL_MECHANISM",
            "KAFKA_SASL_USERNAME",
            "KAFKA_SASL_PASSWORD",
            "KAFKA_SSL_CA_LOCATION",
            "NOTIFICATION_REQUESTS_ENABLED",
            "NOTIFICATION_REQUESTS_TOPIC",
        ):
            self.assertIn(f"{key}=${{{key}:-", mapping)
        self.assertNotIn("AI_REQUESTS_ENABLED", mapping)
        self.assertNotIn("AI_BROKER_URL", mapping)

    def test_gateway_preserves_chat_uri_and_blocks_internal_routes(self):
        nginx = (ROOT / "infra/nginx/nginx.conf").read_text()
        self.assertIn("location ^~ /api/ai/v1/internal/", nginx)
        self.assertIn("location /api/ai/", nginx)
        self.assertIn("proxy_pass http://$ai_backend;", nginx)

    def test_ci_runs_compose_checks_when_configuration_changes(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
        step = next(
            s
            for s in workflow["jobs"]["changes"]["steps"]
            if s.get("uses", "").startswith("dorny/paths-filter")
        )
        shared = yaml.safe_load(step["with"]["filters"])["shared"]
        for path in (
            "scripts/tests/test_ai_compose.py",
            "scripts/tests/test_staging_deployment.py",
        ):
            self.assertTrue(any(fnmatch.fnmatch(path, pattern) for pattern in shared))
