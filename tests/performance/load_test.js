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
const AUTH_TOKEN = __ENV.AUTH_TOKEN || "";
const PROJECT_ID = __ENV.PROJECT_ID || "";
const GITHUB_TASK_ID = __ENV.GITHUB_TASK_ID || "";

if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
  exec.test.abort(
    `ABORTED: Chi cho phep chay kiem thu hieu nang tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (!AUTH_TOKEN || !PROJECT_ID || !GITHUB_TASK_ID) {
  exec.test.abort("Thieu AUTH_TOKEN, PROJECT_ID hoac GITHUB_TASK_ID trong bien moi truong.");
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

function defaultDueDate() {
  return new Date(Date.now() + 30 * 86400 * 1000).toISOString().slice(0, 10);
}

const DEFAULT_DUE_DATE = defaultDueDate();

function uuid4() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.trunc(Math.random() * 16);
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export default function runLoadScenario() {
  const authHeaders = {
    Authorization: `Bearer ${AUTH_TOKEN}`,
    Accept: "application/json",
  };

  const projectRes = http.get(`${BASE_URL}/api/work/projects/${PROJECT_ID}/`, {
    headers: authHeaders,
    tags: { name: "GET project detail" },
  });
  check(projectRes, { "GET project 200": (r) => r.status === 200 });

  const tasksRes = http.get(`${BASE_URL}/api/work/projects/${PROJECT_ID}/tasks/`, {
    headers: authHeaders,
    tags: { name: "GET project tasks" },
  });
  check(tasksRes, { "GET tasks 200": (r) => r.status === 200 });

  const detailRes = http.get(
    `${BASE_URL}/api/work/tasks/${GITHUB_TASK_ID}/?expand=github_links`,
    { headers: authHeaders, tags: { name: "GET task detail expand links" } },
  );
  check(detailRes, { "GET task detail 200": (r) => r.status === 200 });

  const linksRes = http.get(
    `${BASE_URL}/api/work/tasks/${GITHUB_TASK_ID}/github-links/`,
    { headers: authHeaders, tags: { name: "GET github links" } },
  );
  check(linksRes, { "GET github links 200": (r) => r.status === 200 });

  if (__VU <= 5 && __ITER % 10 === 0) {
    const createRes = http.post(
      `${BASE_URL}/api/work/projects/${PROJECT_ID}/tasks/`,
      JSON.stringify({
        title: `Load task VU${__VU}-${__ITER}`,
        priority: "MEDIUM",
        due_date: DEFAULT_DUE_DATE,
      }),
      {
        headers: {
          ...authHeaders,
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        },
        tags: { name: "POST create task" },
      },
    );
    check(createRes, { "POST create task 201": (r) => r.status === 201 });
  }

  sleep(0.25);
}
