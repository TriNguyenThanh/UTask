"""Readiness responses and HTTP method restrictions across Core health aliases."""

from unittest.mock import MagicMock

import pytest
from django.db import OperationalError

from common import views

pytestmark = [
    pytest.mark.unit,
    pytest.mark.parametrize(
        "path", ["/healthz", "/api/auth/healthz", "/api/classroom/healthz", "/api/work/healthz"]
    ),
]


@pytest.fixture
def health_database(monkeypatch):
    database = MagicMock()
    monkeypatch.setattr(views, "connection", database)
    return database


def test_health_get_reports_readiness(client, health_database, path):
    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    health_database.cursor.return_value.__enter__.return_value.execute.assert_called_once_with(
        "SELECT 1"
    )


@pytest.mark.parametrize("failure_phase", ["connect", "query"])
def test_health_get_hides_database_failure(client, health_database, path, failure_phase):
    failure = OperationalError("private connection details")
    if failure_phase == "connect":
        health_database.cursor.side_effect = failure
    else:
        health_database.cursor.return_value.__enter__.return_value.execute.side_effect = failure

    response = client.get(path)

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert b"private" not in response.content


@pytest.mark.parametrize("unavailable", [False, True])
def test_health_head_returns_readiness_without_body(client, health_database, path, unavailable):
    if unavailable:
        health_database.cursor.side_effect = OperationalError("database unavailable")

    response = client.head(path)

    assert response.status_code == (503 if unavailable else 200)
    assert response.content == b""
    health_database.cursor.assert_called_once()


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete", "options", "trace"])
def test_health_rejects_other_methods_before_database_access(client, health_database, path, method):
    response = getattr(client, method)(path)

    assert response.status_code == 405
    assert set(response["Allow"].split(", ")) == {"GET", "HEAD"}
    health_database.cursor.assert_not_called()
