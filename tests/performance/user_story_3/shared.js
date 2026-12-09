import http from "k6/http";
import { check } from "k6";
import exec from "k6/execution";

function stripTrailingSlashes(url) {
  let end = url.length;
  while (end > 0 && url.charAt(end - 1) === "/") {
    end -= 1;
  }
  return url.slice(0, end);
}

export const BASE_URL = stripTrailingSlashes(__ENV.BASE_URL || "http://localhost:8080");
export const LEADER_TOKEN = __ENV.LEADER_TOKEN || "";
export const MEMBER_TOKEN = __ENV.MEMBER_TOKEN || "";
export const MAIN_PROJECT_ID = __ENV.MAIN_PROJECT_ID || "";
export const LINKS_PROJECT_ID = __ENV.LINKS_PROJECT_ID || "";
export const PARENT_TASK_ID = __ENV.PARENT_TASK_ID || "";
export const BLOCKED_TASK_ID = __ENV.BLOCKED_TASK_ID || "";
export const LINKS_TASK_ID = __ENV.LINKS_TASK_ID || "";

// Mọi kịch bản đều phải dừng khi trỏ ra ngoài máy cục bộ hoặc thiếu dữ liệu seed.
export function requireLocalEnvironment(scenarioName) {
  if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
    exec.test.abort(
      `ABORTED: Chi cho phep chay ${scenarioName} tren localhost, nhan duoc: ${BASE_URL}`,
    );
  }
  const missing = [
    LEADER_TOKEN,
    MEMBER_TOKEN,
    MAIN_PROJECT_ID,
    LINKS_PROJECT_ID,
    PARENT_TASK_ID,
    BLOCKED_TASK_ID,
    LINKS_TASK_ID,
  ].some((value) => !value);
  if (missing) {
    exec.test.abort(`Thieu bien moi truong bat buoc cho ${scenarioName}.`);
  }
}

export function uuid4() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.trunc(Math.random() * 16);
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function authHeaders(token, extra = {}) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/json",
    ...extra,
  };
}

// Sáu đường đọc chính của User Story 3, dùng chung cho Load, Spike và Stress.
export function readEndpoints() {
  return [
    {
      name: "task with subtasks",
      url: `${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/?expand=subtasks`,
      token: MEMBER_TOKEN,
    },
    {
      name: "project backlog",
      url: `${BASE_URL}/api/work/projects/${MAIN_PROJECT_ID}/tasks/?page_size=100`,
      token: LEADER_TOKEN,
    },
    {
      name: "blocked task",
      url: `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`,
      token: MEMBER_TOKEN,
    },
    {
      name: "block activities",
      url: `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/activities/?page_size=100`,
      token: MEMBER_TOKEN,
    },
    {
      name: "task github links",
      url: `${BASE_URL}/api/work/tasks/${LINKS_TASK_ID}/github-links/`,
      token: MEMBER_TOKEN,
    },
    {
      name: "project repository",
      url: `${BASE_URL}/api/work/projects/${LINKS_PROJECT_ID}/github/repository/`,
      token: LEADER_TOKEN,
    },
  ];
}

// Gửi lần lượt, dùng khi muốn mỗi request là một mẫu đo độc lập.
export function runSequentialReads(prefix) {
  for (const endpoint of readEndpoints()) {
    const response = http.get(endpoint.url, {
      headers: authHeaders(endpoint.token),
      tags: { name: `${prefix} ${endpoint.name}` },
    });
    check(response, { [`${prefix} ${endpoint.name} 200`]: (r) => r.status === 200 });
  }
}

// Gửi song song trong một vòng lặp, dùng khi cần tạo đỉnh tải tức thời.
export function runBatchedReads(prefix) {
  const endpoints = readEndpoints();
  const responses = http.batch(
    endpoints.map((endpoint) => [
      "GET",
      endpoint.url,
      null,
      { headers: authHeaders(endpoint.token), tags: { name: `${prefix} ${endpoint.name}` } },
    ]),
  );
  endpoints.forEach((endpoint, index) => {
    check(responses[index], { [`${prefix} ${endpoint.name} 200`]: (r) => r.status === 200 });
  });
}

// Đường ghi dùng chung: tạo công việc con thủ công dưới công việc cha đã seed.
export function createSubtask(prefix) {
  const response = http.post(
    `${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/subtasks/`,
    JSON.stringify({
      title: `${prefix} Subtask VU${__VU}-${__ITER}`,
      description_html: "Cong viec con sinh ra trong kiem thu hieu nang.",
      acceptance_criteria: "Khong con loi khi chay lai kich ban.",
    }),
    {
      headers: authHeaders(LEADER_TOKEN, {
        "Content-Type": "application/json",
        "Idempotency-Key": uuid4(),
      }),
      tags: { name: `${prefix} POST create subtask` },
    },
  );
  check(response, { [`${prefix} create subtask 201`]: (r) => r.status === 201 });
}

export function readBlockedTask(tagName) {
  return http.get(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`, {
    headers: authHeaders(LEADER_TOKEN),
    tags: { name: tagName },
  });
}

// Đổi trạng thái chặn theo trạng thái hiện tại; trả về phản hồi để bên gọi kiểm tra.
export function toggleBlockState(task, reason, tagPrefix) {
  const isBlocked = Boolean(task.is_blocked);
  const action = isBlocked ? "unblock" : "block";
  const body = isBlocked
    ? { expected_version: task.version }
    : { expected_version: task.version, blocked_reason: reason };
  return http.patch(`${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/${action}/`, JSON.stringify(body), {
    headers: authHeaders(LEADER_TOKEN, { "Content-Type": "application/json" }),
    tags: { name: `${tagPrefix} PATCH ${action} task` },
  });
}
