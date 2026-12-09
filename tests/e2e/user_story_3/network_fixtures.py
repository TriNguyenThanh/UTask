"""Dữ liệu HTTP giả lập cho UI; không thay thế kiểm thử Backend/full-stack.

Hợp đồng lấy từ apps/web/src/test/workHandlers.{projects,tasks,github}.ts,
handlers/auth.ts và lib/api/chat/dto.ts. Không chèn DOM hay sửa state React.
"""

from __future__ import annotations

import copy
import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse
from uuid import uuid4

PROJECT_ID = "30000000-0000-4000-8000-000000000001"
TASK_ID = "30000000-0000-4000-8000-000000000002"
SPRINT_ID = "30000000-0000-4000-8000-000000000003"
LEADER_ID = "00000000-0000-4000-8000-000000000001"
MEMBER_ID = "00000000-0000-4000-8000-000000000002"
TASK_KEY = "US3-1"
TASK_TITLE = "Thiết kế phân quyền công việc"
AI_TITLE = "Viết kiểm thử phân quyền từ đề xuất AI"
STAMP = "2026-12-09T08:00:00Z"


def envelope(data, *, many=False):
    meta = None
    if many:
        meta = {
            "pagination": {
                "total_count": len(data),
                "page_size": max(1, len(data)),
                "next_cursor": None,
                "prev_cursor": None,
                "has_next": False,
            }
        }
    return {"success": True, "message": "OK", "data": data, "meta": meta, "error": None}


def user(role):
    leader = role == "leader"
    return {
        "id": LEADER_ID if leader else MEMBER_ID,
        "email": f"{role}@utask.test",
        "username": role,
        "student_id": None,
        "display_name": "Nguyễn Hoàng Nam" if leader else "Đặng Thảo Linh",
        "avatar_url": None,
        "roles": ["STUDENT"],
        "first_name": role,
        "last_name": "US3",
        "phone_number": None,
        "bio": None,
        "github_username": None,
        "academic_year": None,
        "faculty": None,
        "timezone": "Asia/Ho_Chi_Minh",
        "preferences": {},
        "has_usable_password": True,
        "linked_providers": [],
        "created_at": STAMP,
    }


class WorkspaceFixture:
    """Một workspace độc lập mỗi test; chỉ phục vụ route được khai báo rõ."""

    def __init__(self):
        self.role = None
        self.calls = []
        self.unhandled = []
        self.turn = None
        self.answer_only = False
        self.hold_events = False
        self.pending_event = None
        self.activities = []
        self.plan = None
        self.project = {
            "id": PROJECT_ID,
            "identifier": "US3",
            "name": "Dự án kiểm thử US3",
            "description": "Quản lý công việc nhóm",
            "target_goals": "Phân quyền đúng",
            "tech_stack": {},
            "start_date": "2026-09-01",
            "end_date": "2027-12-31",
            "classroom_group_id": "us3-group",
            "class_id": None,
            "group_source_version": 1,
            "version": 1,
            "board_revision": 1,
            "github_repo_name": "nhom-nexus/nexus",
            "github_repo_id": "5001",
            "github_connection_status": "CONNECTED",
            "github_synced_at": STAMP,
            "created_at": STAMP,
            "updated_at": STAMP,
            "archived_at": None,
        }
        self.members = [
            {
                "id": f"pm-{role}",
                "user_id": user(role)["id"],
                "display_name": user(role)["display_name"],
                "avatar_url": None,
                "role": role.upper(),
                "status": "ACTIVE",
                "weekly_capacity": 10,
                "github_username": None,
                "github_user_id": None,
                "is_github_verified": False,
                "joined_at": STAMP,
                "left_at": None,
                "updated_at": STAMP,
            }
            for role in ("leader", "member")
        ]
        self.states = [
            {
                "id": f"state-{slug}",
                "project_id": PROJECT_ID,
                "name": name,
                "slug": slug,
                "color": "#94a3b8",
                "sequence": index,
                "group": group,
                "is_default": slug == "todo",
                "created_at": STAMP,
            }
            for index, (slug, name, group) in enumerate(
                [
                    ("backlog", "Backlog", "BACKLOG"),
                    ("todo", "To Do", "UNSTARTED"),
                    ("doing", "In Progress", "STARTED"),
                    ("review", "Code Review", "REVIEW"),
                    ("done", "Done", "COMPLETED"),
                ],
                1,
            )
        ]
        self.sprint = {
            "id": SPRINT_ID,
            "project_id": PROJECT_ID,
            "name": "Sprint US3",
            "goal": "Kiểm thử UI",
            "status": "ACTIVE",
            "start_date": "2026-12-01",
            "end_date": "2027-12-31",
            "sort_order": 1,
            "version": 1,
            "started_at": STAMP,
            "closed_at": None,
            "created_at": STAMP,
            "updated_at": STAMP,
            "archived_at": None,
        }
        self.task = {
            "id": TASK_ID,
            "project_id": PROJECT_ID,
            "sequence_id": 1,
            "code": TASK_KEY,
            "epic_id": None,
            "state_id": "state-todo",
            "parent_id": None,
            "type": "TASK",
            "source": "MANUAL",
            "acceptance_criteria": "Đúng quyền",
            "version": 1,
            "title": TASK_TITLE,
            "description_html": "<p>Thiết kế</p>",
            "description_stripped": "Thiết kế",
            "priority": "MEDIUM",
            "story_points": 3,
            "due_date": "2027-12-31",
            "is_blocked": False,
            "blocked_reason": None,
            "sort_order": 10000,
            "created_by_user_id": LEADER_ID,
            "completed_at": None,
            "created_at": STAMP,
            "updated_at": STAMP,
            "archived_at": None,
            "deleted_at": None,
            "assignee_ids": [MEMBER_ID],
            "label_ids": [],
            "subtasks_count": 0,
            "comments_count": 0,
            "attachments_count": 0,
        }
        self.tasks = [self.task]
        self.links = [
            {
                "id": "link-1",
                "task_id": TASK_ID,
                "link_type": "PULL_REQUEST",
                "github_ref_id": "42",
                "github_title": "US3-1 triển khai phân quyền",
                "github_status": "OPEN",
                "github_url": "https://github.com/nhom-nexus/nexus/pull/42",
                "confirmation_status": "PENDING",
                "confirmed_at": None,
                "is_verified": True,
            }
        ]
        self.repository = {
            "project_id": PROJECT_ID,
            "github_repo_id": "5001",
            "github_repo_owner": "nhom-nexus",
            "github_repo_name": "nexus",
            "github_default_branch": "main",
            "operation_id": None,
            "status": "CONNECTED",
            "connection_generation": 1,
            "source_version": 1,
            "synced_at": STAMP,
            "command_generation": 3,
        }

    def expanded(self, task):
        return {
            **task,
            "state": next(s for s in self.states if s["id"] == task["state_id"]),
            "epic": None,
            "labels": [],
            "assignees": [
                {
                    "user_id": MEMBER_ID,
                    "display_name": user("member")["display_name"],
                    "avatar_url": None,
                }
            ],
            "subtasks": [],
            "relations": [],
            "github_links": self.links,
        }

    def kanban(self):
        columns = []
        for state in self.states:
            rows = [
                {**self.expanded(task), "has_pull_request": bool(self.links)}
                for task in self.tasks
                if task["state_id"] == state["id"]
            ]
            columns.append(
                {
                    "state_id": state["id"],
                    "state_name": state["name"],
                    "state_group": state["group"],
                    "sequence": state["sequence"],
                    "column_total_tasks": len(rows),
                    "has_more": False,
                    "next_cursor": None,
                    "tasks": rows,
                }
            )
        return {
            "project_id": PROJECT_ID,
            "board_revision": self.project["board_revision"],
            "columns": columns,
            "total_columns": len(columns),
            "total_tasks": len(self.tasks),
        }

    def make_turn(self, body):
        now = datetime.now(UTC)
        created = now.isoformat()
        expires = (now + timedelta(minutes=30)).isoformat()
        self.plan = {
            "plan_id": str(uuid4()),
            "project_id": PROJECT_ID,
            "version": 1,
            "digest": "a" * 64,
            "created_at": created,
            "expires_at": expires,
            "actions": [
                {
                    "action_id": "create-tests",
                    "type": "create_task",
                    "fields": {
                        "title": AI_TITLE,
                        "type": "TASK",
                        "priority": "HIGH",
                        "story_points": 3,
                        "acceptance_criteria": "Kiểm tra Leader và Member",
                    },
                }
            ],
        }
        result = (
            {
                "kind": "answer",
                "message": "Có thể chia nhỏ công việc; hãy tạo subtask thủ công theo quyền được giao.",
            }
            if self.answer_only
            else {
                "kind": "plan",
                "message": "Đề xuất công việc ở dạng bản nháp.",
                "plan": self.plan,
            }
        )
        self.turn = {
            "turn_id": str(uuid4()),
            "session_id": body["session_id"],
            "project_id": PROJECT_ID,
            "status": "succeeded",
            "created_at": created,
            "updated_at": created,
            "expires_at": expires,
            "result": result,
        }

    def install(self, page):
        page.route(re.compile(r"^https?://[^/]+/api/"), self.handle)

    def finish_turn(self):
        """Hoàn tất phản hồi HTTP đang chờ sau khi test quan sát trạng thái xử lý."""
        assert self.pending_event is not None, "Chưa nhận request SSE từ UI"
        event = "event: status\ndata: " + json.dumps(self.turn, ensure_ascii=False) + "\n\n"
        self.pending_event.fulfill(
            status=200, content_type="text/event-stream; charset=utf-8", body=event
        )
        self.pending_event = None
        self.hold_events = False

    def handle(self, route):
        request = route.request
        path = urlparse(request.url).path
        method = request.method
        body = request.post_data_json if request.post_data else None
        self.calls.append(
            {
                "method": method,
                "path": path,
                "body": body,
                "key": request.headers.get("idempotency-key"),
            }
        )

        def send(data, status=200, many=False, raw=False):
            route.fulfill(
                status=status,
                content_type="application/json",
                body=json.dumps(data if raw else envelope(data, many=many), ensure_ascii=False),
            )

        if path == "/api/auth/csrf":
            send({"csrf_token": "us3-csrf"})
        elif path == "/api/auth/login" and method == "POST":
            self.role = body["email"].split("@")[0]
            send({"access": "us3-ui-fixture-access", "refresh": "", "user": user(self.role)})
        elif path == "/api/auth/refresh" and method == "POST":
            if self.role:
                send({"access": "us3-ui-fixture-access"})
            else:
                send(
                    {
                        "success": False,
                        "message": "Chưa đăng nhập",
                        "data": None,
                        "meta": None,
                        "error": {"code": "AUTHENTICATION_REQUIRED", "details": []},
                    },
                    401,
                    raw=True,
                )
        elif path == "/api/auth/users/me":
            send(user(self.role))
        elif path == "/api/auth/logout":
            self.role = None
            send(None)
        elif path == "/api/auth/users/batch":
            send([user("leader"), user("member")])
        elif path == "/api/work/me/overview/":
            send(
                {
                    "business_date": "2026-12-09",
                    "formula_version": "v1",
                    "task_counts": {
                        "total_open": 0,
                        "overdue": 0,
                        "due_today": 0,
                        "due_this_week": 0,
                        "no_due": 0,
                        "blocked": 0,
                    },
                    "projects": [],
                    "upcoming_tasks": [],
                }
            )
        elif path == "/api/work/me/tasks/":
            send([], many=True)
        elif path == "/api/work/projects/":
            send([self.project], many=True)
        elif path == f"/api/work/projects/{PROJECT_ID}/":
            send(self.project)
        elif path == f"/api/work/projects/{PROJECT_ID}/members/":
            send(self.members, many=True)
        elif path == f"/api/work/projects/{PROJECT_ID}/states/":
            send(self.states, many=True)
        elif path == f"/api/work/projects/{PROJECT_ID}/sprints/":
            send([self.sprint], many=True)
        elif path == f"/api/work/sprints/{SPRINT_ID}/progress/" and method == "GET":
            # ProgressSerializer/ScopeTotalsSerializer: sprint giả lập chỉ có các task đang mở.
            estimated = [task for task in self.tasks if task["story_points"] is not None]
            send(
                {
                    "sprint_id": SPRINT_ID,
                    "formula_version": "work-metrics-v1",
                    "captured_at": STAMP,
                    "snapshot_version": None,
                    "totals": {
                        "task_count": len(self.tasks),
                        "work_item_count": len(self.tasks),
                        "completed_task_count": 0,
                        "completed_work_item_count": 0,
                        "cancelled_task_count": 0,
                        "cancelled_work_item_count": 0,
                        "blocked_task_count": sum(task["is_blocked"] for task in self.tasks),
                        "overdue_task_count": 0,
                        "estimated_count": len(estimated),
                        "unestimated_count": len(self.tasks) - len(estimated),
                        "known_estimate_points": sum(task["story_points"] for task in estimated),
                        "completed_estimate_points": 0,
                        "cancelled_estimate_points": 0,
                        "completion_percent": 0 if self.tasks else None,
                    },
                }
            )
        elif path == f"/api/work/sprints/{SPRINT_ID}/burndown/" and method == "GET":
            # BurndownSerializer/DaySerializer, snapshot ngày duy nhất của fixture.
            send(
                {
                    "sprint_id": SPRINT_ID,
                    "formula_version": "work-burndown-v1",
                    "captured_at": STAMP,
                    "snapshot_version": None,
                    "window_truncated": False,
                    "days": [
                        {
                            "date": "2026-12-09",
                            "observed_at": STAMP,
                            "scope_work_item_count": len(self.tasks),
                            "remaining_work_item_count": len(self.tasks),
                            "remaining_estimate_points": sum(
                                task["story_points"] or 0 for task in self.tasks
                            ),
                            "unestimated_remaining_count": sum(
                                task["story_points"] is None for task in self.tasks
                            ),
                        }
                    ],
                }
            )
        elif path == f"/api/work/projects/{PROJECT_ID}/tasks/":
            send([self.expanded(task) for task in self.tasks], many=True)
        elif path == f"/api/work/projects/{PROJECT_ID}/kanban/":
            send(self.kanban())
        elif path in (
            f"/api/work/projects/{PROJECT_ID}/epics/",
            f"/api/work/projects/{PROJECT_ID}/labels/",
            f"/api/work/tasks/{TASK_ID}/comments/",
            f"/api/work/tasks/{TASK_ID}/attachments/",
            "/api/classroom/courses/",
            "/api/classroom/classes/",
        ):
            send([], many=True)
        elif path == f"/api/work/tasks/{TASK_ID}/activities/":
            send(self.activities, many=True)
        elif path == f"/api/work/tasks/{TASK_ID}/":
            send(self.expanded(self.task))
        elif (
            path in (f"/api/work/tasks/{TASK_ID}/block/", f"/api/work/tasks/{TASK_ID}/unblock/")
            and method == "PATCH"
        ):
            blocked = path.endswith("/block/")
            self.task.update(
                is_blocked=blocked,
                blocked_reason=body["blocked_reason"] if blocked else None,
                version=self.task["version"] + 1,
            )
            self.project["board_revision"] += 1
            self.activities.append(
                {
                    "id": str(uuid4()),
                    "actor_user_id": user(self.role)["id"],
                    "verb": "updated",
                    "field": "is_blocked",
                    "old_value": json.dumps(not blocked),
                    "new_value": json.dumps(blocked),
                    "created_at": datetime.now(UTC).isoformat(),
                }
            )
            send(self.expanded(self.task))
        elif path == f"/api/work/tasks/{TASK_ID}/github-links/" and method == "GET":
            send(self.links)
        elif path == f"/api/work/tasks/{TASK_ID}/github-links/link-1/confirm/" and method == "POST":
            self.links[0].update(confirmation_status="CONFIRMED", confirmed_at=STAMP)
            send(self.links[0])
        elif path == f"/api/work/tasks/{TASK_ID}/github-links/link-1/" and method == "DELETE":
            self.links.clear()
            send({"unlinked_id": "link-1"})
        elif path == f"/api/work/projects/{PROJECT_ID}/github/repository/" and method == "GET":
            send(self.repository)
        elif path == f"/api/work/projects/{PROJECT_ID}/github/activity/":
            send(
                {
                    "project_id": PROJECT_ID,
                    "status": "CONNECTED",
                    "repo_id": "5001",
                    "repo_owner": "nhom-nexus",
                    "repo_name": "nexus",
                    "default_branch": "main",
                    "connection_generation": 1,
                    "open_pull_requests_count": 1,
                    "branches": [],
                    "commits": [],
                    "pull_requests": [],
                    "issues": [],
                    "synced_at": STAMP,
                    "cached": False,
                }
            )
        elif path == "/api/work/api/v1/notifications":
            send([])
        elif path == "/api/integrations/api/v1/github/account":
            send(
                {
                    "success": True,
                    "data": {
                        "user_id": LEADER_ID,
                        "status": "LINKED",
                        "github_user_id": "12345",
                        "github_username": "nhom-nexus",
                        "verified_at": STAMP,
                        "linked_at": STAMP,
                        "revoked_at": None,
                        "source_version": 1,
                        "authorization_status": "ACTIVE",
                    },
                },
                raw=True,
            )
        elif path == "/api/integrations/api/v1/github/installations":
            send(
                {
                    "success": True,
                    "data": {
                        "items": [
                            {
                                "installation_id": "900",
                                "app_id": "1",
                                "account": {
                                    "id": "7",
                                    "login": "nhom-nexus",
                                    "type": "Organization",
                                },
                                "repository_selection": "selected",
                                "suspended_at": None,
                            }
                        ],
                        "next_page": None,
                    },
                },
                raw=True,
            )
        elif path == "/api/integrations/api/v1/github/installations/900/repositories":
            send(
                {
                    "success": True,
                    "data": {
                        "items": [
                            {
                                "repository_id": "5001",
                                "name": "nexus",
                                "full_name": "nhom-nexus/nexus",
                                "private": False,
                            }
                        ],
                        "next_page": None,
                    },
                },
                raw=True,
            )
        elif path == "/api/ai/v1/chat/turns" and method == "POST":
            self.make_turn(body)
            send({**self.turn, "status": "queued", "result": None}, 202, raw=True)
        elif self.turn and path == f"/api/ai/v1/chat/turns/{self.turn['turn_id']}/events":
            self.pending_event = route
            if not self.hold_events:
                self.finish_turn()
        elif self.turn and path == f"/api/ai/v1/chat/turns/{self.turn['turn_id']}":
            send(
                {**self.turn, "status": "running", "result": None}
                if self.hold_events
                else self.turn,
                raw=True,
            )
        elif (
            self.plan
            and path == f"/api/ai/v1/chat/plans/{self.plan['plan_id']}"
            and method == "GET"
        ):
            # getChatPlan parse publicChatPlanSchema trực tiếp, không bọc Work envelope.
            send(self.plan, raw=True)
        elif path == f"/api/work/projects/{PROJECT_ID}/chat-plans/apply/" and method == "POST":
            created = copy.deepcopy(self.task)
            created.update(
                id=str(uuid4()),
                sequence_id=2,
                code="US3-2",
                title=AI_TITLE,
                source="AI_BACKLOG",
                assignee_ids=[],
            )
            self.tasks.append(created)
            self.project["board_revision"] += 1
            send(
                {
                    "plan_id": self.plan["plan_id"],
                    "project_id": PROJECT_ID,
                    "version": self.plan["version"],
                    "digest": self.plan["digest"],
                    "applied_at": STAMP,
                    "board_revision": self.project["board_revision"],
                    "applied_count": 1,
                    "results": [
                        {
                            "action_id": "create-tests",
                            "type": "create_task",
                            "resource_type": "task",
                            "resource_id": created["id"],
                            "version": 1,
                            "task_code": "US3-2",
                            "title": AI_TITLE,
                        }
                    ],
                }
            )
        else:
            self.unhandled.append(f"{method} {path}")
            route.abort("blockedbyclient")
