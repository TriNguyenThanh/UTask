"""Domain helpers for the Project & Work Management tests (API layer against the real gateway).

`WorkWorld` owns the seeded Classroom topology and logged-in actors; `WorkProject` owns one Project
created through the public API. Setup calls assert their own status so a broken precondition fails
with the backend answer instead of surfacing later as an unrelated assertion.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from backend_api_support import ApiResult, ApiSession

VIETNAM_TZ = timezone(timedelta(hours=7))


def today_vn() -> date:
    """Calendar date in the zone the Work metrics use (Asia/Ho_Chi_Minh, no DST)."""
    return datetime.now(VIETNAM_TZ).date()


def ok(result: ApiResult, status: int = 200) -> Any:
    """Return the response `data`, failing with the full backend answer when the status differs."""
    assert result.status == status, f"expected {status}, got {result.label}: {result.body}"
    return result.data


def eventually(
    fetch: Callable[[], Any], accept: Callable[[Any], bool], timeout: float = 10.0
) -> Any:
    """Poll `fetch()` until `accept(value)`; return the last value so the caller asserts with evidence.

    Browser actions update the screen optimistically, so the stored result may land a moment later.
    """
    deadline = time.monotonic() + timeout
    value = fetch()
    while not accept(value) and time.monotonic() < deadline:
        time.sleep(0.4)
        value = fetch()
    return value


@dataclass
class WorkProject:
    """One Project created by the API, plus the factories tests use to build its content."""

    world: WorkWorld
    data: dict[str, Any]
    group_id: str
    _states: dict[str, str] = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.data["id"]

    def reload(self, actor: str = "leader") -> dict[str, Any]:
        """Re-read the Project (version and board revision move on every write)."""
        self.data = ok(self.world.actor(actor).get(f"/api/work/projects/{self.id}/"))
        return self.data

    def state_id(self, group: str) -> str:
        """First State of a workflow group (`BACKLOG`, `UNSTARTED`, `STARTED`, `REVIEW`, `COMPLETED`...)."""
        if not self._states:
            states = ok(self.world.actor("leader").get(f"/api/work/projects/{self.id}/states/"))
            for state in sorted(states, key=lambda s: s["sequence"]):
                self._states.setdefault(state["group"], state["id"])
        return self._states[group]

    def task(self, *, actor: str = "leader", **fields: Any) -> dict[str, Any]:
        """Create a Task; `assignees` is a list of seeded actor keys translated to user ids."""
        body: dict[str, Any] = {
            "title": f"Công việc {uuid.uuid4().hex[:6]}",
            "due_date": today_vn().isoformat(),
            **fields,
        }
        if "assignees" in body:
            body["assignee_ids"] = [self.world.uid(key) for key in body.pop("assignees")]
        return ok(
            self.world.actor(actor).write("POST", f"/api/work/projects/{self.id}/tasks/", body), 201
        )

    def sprint(self, *, actor: str = "leader", **fields: Any) -> dict[str, Any]:
        """Create a DRAFT Sprint dated today..+13 so it can be started without extra setup."""
        today = today_vn()
        body = {
            "name": f"Sprint {uuid.uuid4().hex[:5]}",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=13)).isoformat(),
            **fields,
        }
        return ok(
            self.world.actor(actor).write("POST", f"/api/work/projects/{self.id}/sprints/", body),
            201,
        )

    def active_sprint(self, *, task_ids: list[str] | None = None) -> dict[str, Any]:
        """Create a Sprint, add `task_ids` as initial scope and start it; returns the ACTIVE Sprint."""
        leader = self.world.actor("leader")
        sprint = self.sprint()
        if task_ids:
            ok(
                leader.write(
                    "POST",
                    f"/api/work/sprints/{sprint['id']}/tasks/",
                    {"expected_version": sprint["version"], "action": "ADD", "task_ids": task_ids},
                )
            )
            sprint = ok(leader.get(f"/api/work/sprints/{sprint['id']}/"))
        return ok(
            leader.write(
                "POST",
                f"/api/work/projects/{self.id}/sprints/{sprint['id']}/start/",
                {"expected_version": sprint["version"]},
            )
        )


class WorkWorld:
    """Seeded actors and groups; sessions are logged in lazily and reused for the whole run."""

    def __init__(self, fixtures: dict[str, Any]) -> None:
        self.fixtures = fixtures
        self._sessions: dict[str, ApiSession] = {}

    def uid(self, key: str) -> str:
        return self.fixtures["users"][key]["id"]

    def email(self, key: str) -> str:
        return self.fixtures["users"][key]["email"]

    @property
    def password(self) -> str:
        return self.fixtures["password"]

    def actor(self, key: str | None) -> ApiSession:
        """Logged-in session for a seeded actor; `None` is an anonymous guest."""
        if key is None:
            return ApiSession()
        if key not in self._sessions:
            self._sessions[key] = ApiSession(self.email(key), self.password)
        return self._sessions[key]

    def project(
        self, *, group: dict[str, str] | None = None, actor: str = "leader", **fields: Any
    ) -> WorkProject:
        """Create a Project from `group` (default: the shared main group) as `actor`."""
        group = group or self.fixtures["main"]
        body = {
            "identifier": "W" + uuid.uuid4().hex[:8].upper(),
            "name": f"Dự án {uuid.uuid4().hex[:6]}",
            "classroom_group_id": group["group_id"],
            **fields,
        }
        data = ok(self.actor(actor).write("POST", "/api/work/projects/", body), 201)
        return WorkProject(self, data, group["group_id"])
