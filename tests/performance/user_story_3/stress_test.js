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
  exec.test.abort(`ABORTED: Chi cho phep chay Stress Test tren localhost, nhan duoc: ${BASE_URL}`);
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
  exec.test.abort("Thieu bien moi truong bat buoc cho Stress Test User Story 3.");
}

// Tăng tải theo bậc thang để quan sát ngưỡng bão hòa của đường đọc công việc và liên kết GitHub.
export const options = {
  stages: [
    { duration: "10s", target: 15 },
    { duration: "15s", target: 35 },
    { duration: "15s", target: 70 },
    { duration: "10s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<2000"],
    checks: ["rate>0.95"],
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

export default function runUs3StressScenario() {
  const parentRes = http.get(`${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/?expand=subtasks`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "Stress task with subtasks" },
  });
  check(parentRes, { "Stress task with subtasks 200": (r) => r.status === 200 });

  const backlogRes = http.get(
    `${BASE_URL}/api/work/projects/${MAIN_PROJECT_ID}/tasks/?page_size=100`,
    {
      headers: authHeaders(LEADER_TOKEN),
      tags: { name: "Stress project backlog" },
    },
  );
  check(backlogRes, { "Stress project backlog 200": (r) => r.status === 200 });

  const activitiesRes = http.get(
    `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/activities/?page_size=100`,
    {
      headers: authHeaders(MEMBER_TOKEN),
      tags: { name: "Stress block activities" },
    },
  );
  check(activitiesRes, { "Stress block activities 200": (r) => r.status === 200 });

  const linksRes = http.get(`${BASE_URL}/api/work/tasks/${LINKS_TASK_ID}/github-links/`, {
    headers: authHeaders(MEMBER_TOKEN),
    tags: { name: "Stress task github links" },
  });
  check(linksRes, { "Stress task github links 200": (r) => r.status === 200 });

  const repoRes = http.get(`${BASE_URL}/api/work/projects/${LINKS_PROJECT_ID}/github/repository/`, {
    headers: authHeaders(LEADER_TOKEN),
    tags: { name: "Stress project repository" },
  });
  check(repoRes, { "Stress project repository 200": (r) => r.status === 200 });

  // Đường ghi chỉ chạy thưa trên một phần VU để đo chi phí tạo công việc con dưới tải cao.
  if (__VU <= 6 && __ITER % 15 === 0) {
    const subtaskRes = http.post(
      `${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/subtasks/`,
      JSON.stringify({
        title: `Stress US3 Subtask VU${__VU}-${__ITER}`,
        description_html: "Cong viec con sinh ra trong stress test.",
        acceptance_criteria: "Khong con loi khi chay lai kich ban.",
      }),
      {
        headers: authHeaders(LEADER_TOKEN, {
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        }),
        tags: { name: "Stress POST create subtask" },
      },
    );
    check(subtaskRes, { "Stress create subtask 201": (r) => r.status === 201 });
  }

  sleep(0.2);
}
