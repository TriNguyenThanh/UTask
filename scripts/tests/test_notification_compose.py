"""Notification topology and shared PostgreSQL credential regression checks."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.discover_services import load_compose_services

ROOT = Path(__file__).resolve().parents[2]


class NotificationComposeTests(unittest.TestCase):
    def test_requests_consumer_has_worker_metadata_and_no_public_endpoint(self):
        for filename in ("docker-compose.yml", "docker-compose.staging.yml"):
            with self.subTest(filename=filename):
                services = load_compose_services(ROOT / filename)
                consumer = services["notification-consumer"]
                self.assertEqual(
                    consumer["command"],
                    [
                        "python",
                        "manage.py",
                        "consume_notifications",
                    ],
                )
                self.assertEqual(
                    consumer["env_file"], services["notification-service"]["env_file"]
                )
                self.assertEqual(
                    consumer["x-deploy"],
                    {"role": "worker", "application": "notification-service"},
                )
                self.assertNotIn("ports", consumer)
                self.assertNotIn("environment", consumer)
                self.assertEqual(consumer["restart"], "unless-stopped")
                self.assertTrue(consumer["init"])
                self.assertEqual(
                    consumer["deploy"]["resources"]["limits"]["memory"], "256M"
                )
                self.assertEqual(
                    {
                        name
                        for name, process in services.items()
                        if "consume_notifications" in process.get("command", [])
                    },
                    {"notification-consumer"},
                )
                expected = {
                    "notification-service",
                    "notification-worker",
                    "notification-consumer",
                }
                if "staging" not in filename:
                    expected.add("notification-migrate")
                self.assertEqual(
                    {name for name in services if name.startswith("notification-")},
                    expected,
                )

    def test_requests_rollout_defaults_and_custom_values_reach_runtime(self):
        source_defaults = {
            "NOTIFICATION_IDENTITY_ENABLED": "false",
            "NOTIFICATION_WORK_ENABLED": "false",
            "IDENTITY_KAFKA_TOPIC": "utask.identity.events",
            "WORK_KAFKA_TOPIC": "utask.work.events",
            "NOTIFICATION_IDENTITY_KAFKA_GROUP": "notification-identity-v1",
            "NOTIFICATION_WORK_KAFKA_GROUP": "notification-work-v1",
        }
        source_custom = {
            "NOTIFICATION_IDENTITY_ENABLED": "true",
            "NOTIFICATION_WORK_ENABLED": "true",
            "IDENTITY_KAFKA_TOPIC": "fixture.identity.events",
            "WORK_KAFKA_TOPIC": "fixture.work.events",
            "NOTIFICATION_IDENTITY_KAFKA_GROUP": "fixture-notification-identity",
            "NOTIFICATION_WORK_KAFKA_GROUP": "fixture-notification-work",
        }
        defaults = {
            "NOTIFICATION_REQUESTS_ENABLED": "false",
            "NOTIFICATION_REQUESTS_TOPIC": "utask.notification.requests",
            "NOTIFICATION_REQUESTS_KAFKA_GROUP": "notification-requests-v1",
            "NOTIFICATION_OPERATIONS_EMAILS": "",
            "NOTIFICATION_DEADLETTER_ENABLED": "false",
        }
        custom = {
            "NOTIFICATION_REQUESTS_ENABLED": "true",
            "NOTIFICATION_REQUESTS_TOPIC": "fixture.notification.requests",
            "NOTIFICATION_REQUESTS_KAFKA_GROUP": "fixture-notification-requests",
            "NOTIFICATION_OPERATIONS_EMAILS": "operations@example.invalid,oncall@example.invalid",
            "NOTIFICATION_DEADLETTER_ENABLED": "true",
        }
        base_environment = {
            key: value
            for key, value in os.environ.items()
            if key not in defaults | source_defaults
            and not key.startswith(("COMPOSE_", "UTASK_"))
        }
        base_environment.update(UTASK_IMAGE_PREFIX="test/utask", UTASK_IMAGE_TAG="test")
        for filename in ("docker-compose.yml", "docker-compose.staging.yml"):
            for overrides in ({}, custom):
                expected = defaults | overrides
                with self.subTest(filename=filename, custom=bool(overrides)):
                    result = subprocess.run(
                        [
                            "docker",
                            "compose",
                            "--env-file",
                            ".env.example",
                            "-f",
                            filename,
                            "--profile",
                            "*",
                            "config",
                            "--format",
                            "json",
                        ],
                        cwd=ROOT,
                        env=base_environment
                        | overrides
                        | (source_custom if overrides else {}),
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    services = json.loads(result.stdout)["services"]
                    expected_sources = source_defaults | (
                        source_custom if overrides else {}
                    )
                    consumer_environment = services["notification-consumer"][
                        "environment"
                    ]
                    for key, value in expected_sources.items():
                        runtime_key = {
                            "IDENTITY_KAFKA_TOPIC": "KAFKA_IDENTITY_TOPIC",
                            "WORK_KAFKA_TOPIC": "KAFKA_WORK_TOPIC",
                        }.get(key, key)
                        self.assertEqual(consumer_environment[runtime_key], value)
                    for name, process in services.items():
                        if not name.startswith(
                            ("core-", "integration-", "notification-")
                        ):
                            continue
                        values = process["environment"]
                        self.assertEqual(
                            values["NOTIFICATION_REQUESTS_ENABLED"],
                            expected["NOTIFICATION_REQUESTS_ENABLED"],
                        )
                        if name.startswith("notification-"):
                            self.assertEqual(
                                values["KAFKA_REQUESTS_TOPIC"],
                                expected["NOTIFICATION_REQUESTS_TOPIC"],
                            )
                            for key in defaults.keys() - {
                                "NOTIFICATION_REQUESTS_ENABLED",
                                "NOTIFICATION_REQUESTS_TOPIC",
                            }:
                                self.assertEqual(values[key], expected[key])
                        else:
                            self.assertEqual(
                                values["NOTIFICATION_REQUESTS_TOPIC"],
                                expected["NOTIFICATION_REQUESTS_TOPIC"],
                            )
                            self.assertNotIn("NOTIFICATION_OPERATIONS_EMAILS", values)
                    if "staging" not in filename:
                        self.assertEqual(
                            services["kafka"]["environment"][
                                "NOTIFICATION_REQUESTS_TOPIC"
                            ],
                            expected["NOTIFICATION_REQUESTS_TOPIC"],
                        )

    def test_local_topic_preparation_includes_requests_topic_mapping(self):
        mapping = (ROOT / "infra/env/kafka-startup.env").read_text()
        script = (ROOT / "infra/kafka/start-kafka.sh").read_text()
        self.assertIn(
            "NOTIFICATION_REQUESTS_TOPIC=${NOTIFICATION_REQUESTS_TOPIC:-utask.notification.requests}",
            mapping,
        )
        self.assertIn(
            '"${NOTIFICATION_REQUESTS_TOPIC:-utask.notification.requests}"', script
        )

    def test_runtime_processes_share_image_and_wait_for_migration(self):
        for filename in ("docker-compose.yml", "docker-compose.staging.yml"):
            with self.subTest(filename=filename):
                services = load_compose_services(ROOT / filename)
                api = services["notification-service"]
                self.assertIn("./infra/env/database.env", api["env_file"])
                runtime_names = (
                    "notification-service",
                    "notification-worker",
                    "notification-consumer",
                )
                for name in runtime_names:
                    process = services[name]
                    self.assertEqual(process["image"], api["image"])
                    self.assertEqual(process["profiles"], ["notification-service"])
                    if "staging" in filename:
                        if name != "notification-service":
                            self.assertEqual(
                                process["depends_on"]["notification-service"][
                                    "condition"
                                ],
                                "service_healthy",
                            )
                    else:
                        self.assertEqual(
                            process["depends_on"]["notification-migrate"]["condition"],
                            "service_completed_successfully",
                        )
                    self.assertTrue(process["healthcheck"]["test"])
                self.assertNotIn("notification-beat", services)
                self.assertIn("-B", services["notification-worker"]["command"])
                if "staging" in filename:
                    # Staging runs manage.py migrate explicitly in scripts/deploy_staging.sh.
                    self.assertNotIn("notification-migrate", services)
                else:
                    self.assertEqual(
                        services["notification-migrate"]["command"],
                        ["python", "manage.py", "migrate", "--noinput"],
                    )
                for name in ("notification-consumer",):
                    self.assertEqual(
                        services[name]["depends_on"]["kafka"],
                        {
                            "condition": "service_healthy",
                            "required": False,
                        },
                    )

    def test_all_processes_use_shared_database_credentials(self):
        for filename in ("docker-compose.yml", "docker-compose.staging.yml"):
            for legacy_user in ("shared_user", "old_notification_user"):
                with (
                    self.subTest(filename=filename, legacy_user=legacy_user),
                    patch.dict(
                        os.environ,
                        {
                            "POSTGRES_USER": "shared_user",
                            "POSTGRES_PASSWORD": "shared-test-only",
                            "NOTIFICATION_DB_USER": legacy_user,
                            "NOTIFICATION_DB_PASSWORD": "ignored-legacy-password",
                        },
                    ),
                ):
                    result = subprocess.run(
                        [
                            "docker",
                            "compose",
                            "--env-file",
                            ".env.example",
                            "-f",
                            filename,
                            "--profile",
                            "notification-service",
                            "config",
                            "--format",
                            "json",
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    services = json.loads(result.stdout)["services"]
                    for name, process in services.items():
                        if not name.startswith("notification-"):
                            continue
                        environment = process["environment"]
                        self.assertEqual(environment["POSTGRES_USER"], "shared_user")
                        self.assertEqual(
                            environment["POSTGRES_PASSWORD"], "shared-test-only"
                        )
                        self.assertEqual(
                            environment["DATABASE_NAME"], "notification_db"
                        )
                        self.assertNotIn("NOTIFICATION_DB_USER", environment)
                        self.assertNotIn("NOTIFICATION_DB_PASSWORD", environment)
                    self.assertEqual(
                        services["notification-service"]["environment"]["SMTP_PORT"],
                        "587",
                    )

    def test_bootstrap_accepts_shared_login_without_altering_roles(self):
        for legacy_user in ("shared_user", "old_notification_user"):
            with (
                self.subTest(legacy_user=legacy_user),
                tempfile.TemporaryDirectory() as directory,
            ):
                fixture = Path(directory)
                psql = fixture / "psql"
                psql.write_text(
                    "#!/usr/bin/env python3\n"
                    "import json, os, sys\n"
                    "with open(os.environ['PSQL_CALLS'], 'a') as output:\n"
                    "    output.write(json.dumps({'args':sys.argv[1:], "
                    "'sql':sys.stdin.read()})+'\\n')\n"
                )
                psql.chmod(0o755)
                calls = fixture / "calls.jsonl"
                environment = os.environ | {
                    "PATH": directory + os.pathsep + os.environ["PATH"],
                    "PSQL_CALLS": str(calls),
                    "POSTGRES_USER": "shared_user",
                    "POSTGRES_DB": "postgres",
                    "CORE_DB_NAME": "core_test",
                    "INTEGRATION_DB_NAME": "integration_test",
                    "AI_DB_NAME": "ai_test",
                    "NOTIFICATION_DB_NAME": "notification_test",
                    "NOTIFICATION_DB_USER": legacy_user,
                    "NOTIFICATION_DB_PASSWORD": "legacy-test-only",
                }
                for _ in range(2):
                    result = subprocess.run(
                        ["sh", str(ROOT / "infra/postgres/init-databases.sh")],
                        env=environment,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                invoked = [json.loads(line) for line in calls.read_text().splitlines()]
                self.assertEqual(len(invoked), 8)
                for call in invoked:
                    self.assertIn("CREATE DATABASE", call["sql"])
                    self.assertNotIn("ALTER ROLE", call["sql"])
                    self.assertNotIn("REVOKE", call["sql"])
                    self.assertIn("shared_user", call["args"])
