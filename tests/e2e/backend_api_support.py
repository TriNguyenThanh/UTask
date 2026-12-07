"""Helpers for the role and authorization tests: isolated seed and a cookie-aware API client."""

from __future__ import annotations

import http.cookiejar
import json
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SEED_SCRIPT = Path(__file__).resolve().parent / "seed_authorization_fixtures.py"
LIFECYCLE_SEED_SCRIPT = Path(__file__).resolve().parent / "seed_classroom_lifecycle_fixtures.py"
WORK_SEED_SCRIPT = Path(__file__).resolve().parent / "seed_project_work_fixtures.py"
GATEWAY = "http://localhost:8080"


def run_seed_script(script: Path, start: str, end: str) -> dict[str, Any]:
    """Run a seed script inside the local core-service container and return its JSON payload."""
    import base64

    encoded = base64.b64encode(script.read_bytes()).decode("ascii")
    loader = f"import base64; exec(base64.b64decode({encoded!r}).decode('utf-8'))"
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "utask-core-service-1",
            "/app/.venv/bin/python",
            "manage.py",
            "shell",
        ],
        input=loader,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Seed failed (exit {proc.returncode}): {proc.stderr[-2000:]}")
    raw = proc.stdout
    return json.loads(raw[raw.index(start) + len(start) : raw.index(end)].strip())


def seed_authorization_fixtures() -> dict[str, Any]:
    return run_seed_script(SEED_SCRIPT, "__UTASK_AUTHZ_ENV_START__", "__UTASK_AUTHZ_ENV_END__")


def seed_lifecycle_fixtures() -> dict[str, Any]:
    return run_seed_script(
        LIFECYCLE_SEED_SCRIPT, "__UTASK_LIFECYCLE_ENV_START__", "__UTASK_LIFECYCLE_ENV_END__"
    )


def seed_project_work_fixtures() -> dict[str, Any]:
    return run_seed_script(WORK_SEED_SCRIPT, "__UTASK_WORK_ENV_START__", "__UTASK_WORK_ENV_END__")


@dataclass(frozen=True)
class ApiResult:
    status: int
    code: str
    body: Any

    @property
    def label(self) -> str:
        return f"{self.status} {self.code}".strip()

    @property
    def data(self) -> Any:
        return self.body.get("data") if isinstance(self.body, dict) else None


class ApiSession:
    """Cookie + bearer client against the real gateway. Mirrors what the browser app sends."""

    def __init__(self, email: str | None = None, password: str | None = None) -> None:
        self._jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))
        self._token: str | None = None
        self.request("GET", "/api/auth/csrf")
        if email:
            result = self.request("POST", "/api/auth/login", {"email": email, "password": password})
            assert result.status == 200, f"login failed: {result.label}"
            self._token = (result.body.get("data") or {}).get("access")

    def request(
        self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None
    ) -> ApiResult:
        merged = {"Content-Type": "application/json", **(headers or {})}
        for cookie in self._jar:
            if cookie.name == "csrftoken":
                merged["X-CSRFToken"] = cookie.value
        if self._token:
            merged["Authorization"] = f"Bearer {self._token}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(GATEWAY + path, data=data, method=method, headers=merged)
        try:
            with self._opener.open(req, timeout=20) as resp:
                status, text = resp.status, resp.read().decode()
        except urllib.error.HTTPError as err:
            status, text = err.code, err.read().decode()
        try:
            parsed = json.loads(text) if text else None
        except json.JSONDecodeError:
            parsed = text[:200]
        code = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            code = parsed["error"].get("code", "")
        return ApiResult(status, code, parsed)

    def get(self, path: str) -> ApiResult:
        return self.request("GET", path)

    def write(self, method: str, path: str, body: Any = None, key: str | None = None) -> ApiResult:
        """Mutating call with an `Idempotency-Key` (a fresh one unless `key` is reused on purpose)."""
        import uuid

        return self.request(method, path, body, {"Idempotency-Key": key or str(uuid.uuid4())})
