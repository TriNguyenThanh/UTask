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
const LEADER_TOKEN = __ENV.LEADER_TOKEN || "";
const MEMBER_TOKEN = __ENV.MEMBER_TOKEN || "";
const MAIN_PROJECT_ID = __ENV.MAIN_PROJECT_ID || "";
const LINKS_PROJECT_ID = __ENV.LINKS_PROJECT_ID || "";
const PARENT_TASK_ID = __ENV.PARENT_TASK_ID || "";
const BLOCKED_TASK_ID = __ENV.BLOCKED_TASK_ID || "";
const LINKS_TASK_ID = __ENV.LINKS_TASK_ID || "";

if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
  exec.test.abort(
    `ABORTED: Chi cho phep chay kiem thu hieu nang tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (
  !LEADER_TOKEN ||
  !MEMBER_TOKEN ||
  !MAIN_PROJECT_ID ||
  !LINKS_PROJECT_ID ||
  !PARENT_TASK_ID ||
  !BLOCKED_TASK_ID ||
  !LINKS_TASK_ID
) {
  exec.test.abort("Thieu bien moi truong bat buoc cho Load Test User Story 3.");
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
  // Trạng thái chặn ban đầu quyết định VU 1 gỡ hay đặt trở ngại trước, tránh xung đột phiên bản.
  const blockedRes = http.get(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`, {
    headers: authHeaders(LEADER_TOKEN),
  });
  if (blockedRes.status !== 200) {
    exec.test.abort(`Setup doc cong viec chan that bai: status=${blockedRes.status}`);
  }
  return { startsBlocked: Boolean(blockedRes.json("data.is_blocked")) };
}

export default function runUs3LoadScenario(data) {
  // US3-01: đọc công việc cha kèm danh sách công việc con.
  const parentRes = http.get(`${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/?expand=subtasks`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US3-01 GET task with subtasks" },
  });
  check(parentRes, { "US3-01 task expand subtasks 200": (r) => r.status === 200 });

  // US3-02: đọc danh sách công việc của dự án, nguồn đối chiếu kế hoạch AI.
  const backlogRes = http.get(`${BASE_URL}/api/work/projects/${MAIN_PROJECT_ID}/tasks/?page_size=100`, {
    headers: authHeaders(LEADER_TOKEN),
    tags: { name: "US3-02 GET project backlog" },
  });
  check(backlogRes, { "US3-02 project backlog 200": (r) => r.status === 200 });

  // US3-03: đọc công việc bị chặn và nhật ký lý do.
  const blockedRes = http.get(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US3-03 GET blocked task" },
  });
  check(blockedRes, { "US3-03 blocked task 200": (r) => r.status === 200 });

  const activitiesRes = http.get(
    `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/activities/?page_size=100`,
    {
      headers: authHeaders(MEMBER_TOKEN),
      tags: { name: "US3-03 GET block activities" },
    },
  );
  check(activitiesRes, { "US3-03 block activities 200": (r) => r.status === 200 });

  // US3-04: đọc liên kết GitHub của công việc.
  const linksRes = http.get(`${BASE_URL}/api/work/tasks/${LINKS_TASK_ID}/github-links/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "US3-04 GET task github links" },
  });
  check(linksRes, { "US3-04 github links 200": (r) => r.status === 200 });

  // US3-05: đọc trạng thái kho mã nguồn của dự án.
  const repoRes = http.get(`${BASE_URL}/api/work/projects/${LINKS_PROJECT_ID}/github/repository/`, {
    headers: authHeaders(LEADER_TOKEN),
    tags: { name: "US3-05 GET project repository" },
  });
  check(repoRes, { "US3-05 project repository 200": (r) => r.status === 200 });

  // US3-01 ghi: ~10% vòng lặp trên một phần VU tạo công việc con thủ công.
  if (__VU <= 4 && __ITER % 10 === 0) {
    const subtaskRes = http.post(
      `${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/subtasks/`,
      JSON.stringify({
        title: `Perf US3 Subtask VU${__VU}-${__ITER}`,
        description_html: "Cong viec con sinh ra trong kiem thu hieu nang.",
        acceptance_criteria: "Khong con loi khi chay lai kich ban.",
      }),
      {
        headers: authHeaders(LEADER_TOKEN, {
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        }),
        tags: { name: "US3-01 POST create subtask" },
      },
    );
    check(subtaskRes, { "US3-01 create subtask 201": (r) => r.status === 201 });
  }

  // US3-03 ghi: chỉ VU 1 đổi trạng thái chặn tuần tự để không tranh chấp expected_version.
  if (__VU === 1 && __ITER % 10 === 0) {
    const currentRes = http.get(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`, {
      headers: authHeaders(LEADER_TOKEN),
      tags: { name: "US3-03 GET task version" },
    });
    if (currentRes.status === 200) {
      const version = currentRes.json("data.version");
      const isBlocked = Boolean(currentRes.json("data.is_blocked"));
      const action = isBlocked ? "unblock" : "block";
      const body = isBlocked
        ? { expected_version: version }
        : { expected_version: version, blocked_reason: `Cho ket qua kiem thu hieu nang ${__ITER}` };
      const toggleRes = http.patch(
        `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/${action}/`,
        JSON.stringify(body),
        {
          headers: authHeaders(LEADER_TOKEN, { "Content-Type": "application/json" }),
          tags: { name: `US3-03 PATCH ${action} task` },
        },
      );
      check(toggleRes, { "US3-03 doi trang thai chan 200": (r) => r.status === 200 });
    }
  }

  sleep(0.25);
}

export function teardown(data) {
  // Trả công việc về đúng trạng thái chặn ban đầu để lần chạy sau lặp lại được.
  const currentRes = http.get(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`, {
    headers: authHeaders(LEADER_TOKEN),
  });
  if (currentRes.status !== 200) {
    return;
  }
  const isBlocked = Boolean(currentRes.json("data.is_blocked"));
  if (isBlocked === data.startsBlocked) {
    return;
  }
  const version = currentRes.json("data.version");
  const action = isBlocked ? "unblock" : "block";
  const body = isBlocked
    ? { expected_version: version }
    : { expected_version: version, blocked_reason: "Khoi phuc trang thai sau kiem thu hieu nang" };
  http.patch(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/${action}/`, JSON.stringify(body), {
    headers: authHeaders(LEADER_TOKEN, { "Content-Type": "application/json" }),
  });
}
