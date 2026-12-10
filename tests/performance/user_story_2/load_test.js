import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";

function stripTrailingSlashes(url) {
  let end = url.length;
  while (end > 0 && url.charAt(end - 1) === "/") {
    end -= 1;
  }
  return url.slice(0, end);
}

const BASE_URL = stripTrailingSlashes(__ENV.BASE_URL || "http://localhost:8080");
const TEACHER_TOKEN = __ENV.TEACHER_TOKEN || "";
const LEADER_TOKEN = __ENV.LEADER_TOKEN || "";
const MEMBER_TOKEN = __ENV.MEMBER_TOKEN || "";
const JOINER_TOKEN = __ENV.JOINER_TOKEN || "";
const MEMBER_ID = __ENV.MEMBER_ID || "";
const VALID_CLASS_CODE = __ENV.VALID_CLASS_CODE || "";
const PROJECT_CREATE_ID = __ENV.PROJECT_CREATE_ID || "";
const PROJECT_WORKFLOW_ID = __ENV.PROJECT_WORKFLOW_ID || "";
const WF_TASK_ID = __ENV.WF_TASK_ID || "";

if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
  exec.test.abort(
    `ABORTED: Chi cho phep chay kiem thu hieu nang tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (
  !TEACHER_TOKEN ||
  !LEADER_TOKEN ||
  !MEMBER_TOKEN ||
  !JOINER_TOKEN ||
  !MEMBER_ID ||
  !VALID_CLASS_CODE ||
  !PROJECT_CREATE_ID ||
  !PROJECT_WORKFLOW_ID ||
  !WF_TASK_ID
) {
  exec.test.abort("Thieu bien moi truong bat buoc cho Load Test User Story 2.");
}

export const options = {
  stages: [
    { duration: "10s", target: 20 },
    { duration: "25s", target: 20 },
    { duration: "5s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<500"],
    checks: ["rate>0.99"],
  },
};

function uuid4() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.trunc(Math.random() * 16);
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function authHeaders(token, extra = {}) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/json",
    ...extra,
  };
}

export function setup() {
  // Seed idempotent initial class enrollment once before concurrent VUs re-join.
  const joinRes = http.post(
    `${BASE_URL}/api/classroom/classes/join/`,
    JSON.stringify({ code: VALID_CLASS_CODE }),
    {
      headers: authHeaders(JOINER_TOKEN, {
        "Content-Type": "application/json",
        "Idempotency-Key": uuid4(),
      }),
    },
  );
  if (joinRes.status !== 200 && joinRes.status !== 201) {
    exec.test.abort(`Setup join class that bai: status=${joinRes.status}`);
  }

  const statesRes = http.get(`${BASE_URL}/api/work/projects/${PROJECT_CREATE_ID}/states/`, {
    headers: authHeaders(LEADER_TOKEN),
  });
  if (statesRes.status !== 200) {
    exec.test.abort(`Setup states that bai: status=${statesRes.status}`);
  }
  const statesPayload = statesRes.json("data") || [];
  const inProgressState = statesPayload.find((s) => s.group === "STARTED");
  if (!inProgressState) {
    exec.test.abort("Khong tim thay trang thai STARTED trong project_create.");
  }

  return { inProgressStateId: inProgressState.id };
}

export default function runUs2LoadScenario(data) {
  // US2-01: Session verification
  const meRes = http.get(`${BASE_URL}/api/auth/users/me`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US2-01 GET auth me" },
  });
  check(meRes, { "US2-01 auth me 200": (r) => r.status === 200 });

  // US2-02: Teacher class listing
  const teacherClassesRes = http.get(`${BASE_URL}/api/classroom/classes/`, {
    headers: authHeaders(TEACHER_TOKEN),
    tags: { name: "US2-02 GET teacher classes" },
  });
  check(teacherClassesRes, { "US2-02 teacher classes 200": (r) => r.status === 200 });

  // US2-03: Student class listing + periodic idempotent join check
  const studentClassesRes = http.get(`${BASE_URL}/api/classroom/classes/`, {
    headers: authHeaders(JOINER_TOKEN),
    tags: { name: "US2-03 GET student classes" },
  });
  check(studentClassesRes, { "US2-03 student classes 200": (r) => r.status === 200 });

  if (__VU <= 4 && __ITER % 10 === 0) {
    const rejoinRes = http.post(
      `${BASE_URL}/api/classroom/classes/join/`,
      JSON.stringify({ code: VALID_CLASS_CODE }),
      {
        headers: authHeaders(JOINER_TOKEN, {
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        }),
        tags: { name: "US2-03 POST join class idempotent" },
      },
    );
    check(rejoinRes, {
      "US2-03 rejoin 200": (r) => r.status === 200 && Boolean(r.json("data.id")),
    });
  }

  // US2-04: Member My Work, Kanban board, activity log, and project progress dashboard
  const myTasksRes = http.get(
    `${BASE_URL}/api/work/me/tasks/?project_id=${PROJECT_WORKFLOW_ID}`,
    {
      headers: authHeaders(MEMBER_TOKEN),
      tags: { name: "US2-04 GET my tasks" },
    },
  );
  check(myTasksRes, { "US2-04 my tasks 200": (r) => r.status === 200 });

  const kanbanRes = http.get(`${BASE_URL}/api/work/projects/${PROJECT_WORKFLOW_ID}/kanban/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US2-04 GET kanban" },
  });
  check(kanbanRes, { "US2-04 kanban 200": (r) => r.status === 200 });

  const activitiesRes = http.get(`${BASE_URL}/api/work/tasks/${WF_TASK_ID}/activities/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US2-04 GET task activities" },
  });
  check(activitiesRes, { "US2-04 activities 200": (r) => r.status === 200 });

  const dashboardRes = http.get(`${BASE_URL}/api/work/projects/${PROJECT_WORKFLOW_ID}/dashboard/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US2-04 GET project dashboard" },
  });
  check(dashboardRes, { "US2-04 dashboard 200": (r) => r.status === 200 });

  // US1-03: Leader creates task with due_date and assignee (~10% iterations on subset of VUs)
  if (__VU <= 4 && __ITER % 10 === 0) {
    const createRes = http.post(
      `${BASE_URL}/api/work/projects/${PROJECT_CREATE_ID}/tasks/`,
      JSON.stringify({
        title: `Perf US2 Task VU${__VU}-${__ITER}`,
        priority: "MEDIUM",
        story_points: 3,
        due_date: "2027-06-30",
        assignee_ids: [MEMBER_ID],
      }),
      {
        headers: authHeaders(LEADER_TOKEN, {
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        }),
        tags: { name: "US1-03 POST create task" },
      },
    );
    const createdOk = check(createRes, { "US1-03 create task 201": (r) => r.status === 201 });

    // Only VU 1 sequentially transitions its created task to prevent column neighbor race conflicts.
    if (createdOk && __VU === 1) {
      const taskId = createRes.json("data.id");
      const version = createRes.json("data.version");
      const listRes = http.get(
        `${BASE_URL}/api/work/projects/${PROJECT_CREATE_ID}/tasks/?state_id=${data.inProgressStateId}`,
        {
          headers: authHeaders(LEADER_TOKEN),
          tags: { name: "US2-04 GET column tail" },
        },
      );
      let prevTaskId = null;
      if (listRes.status === 200) {
        const items = listRes.json("data") || [];
        if (items.length > 0) {
          const tailTask = items.reduce((best, cur) =>
            cur.sort_order > best.sort_order ||
            (cur.sort_order === best.sort_order && cur.id > best.id)
              ? cur
              : best,
          );
          prevTaskId = tailTask.id;
        }
      }
      const transRes = http.patch(
        `${BASE_URL}/api/work/tasks/${taskId}/transition/`,
        JSON.stringify({
          expected_version: version,
          target_state_id: data.inProgressStateId,
          previous_task_id: prevTaskId,
          next_task_id: null,
        }),
        {
          headers: authHeaders(LEADER_TOKEN, { "Content-Type": "application/json" }),
          tags: { name: "US2-04 PATCH transition task" },
        },
      );
      check(transRes, { "US2-04 transition 200": (r) => r.status === 200 });
    }
  }

  sleep(0.25);
}
