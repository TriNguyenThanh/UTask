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
  exec.test.abort(`ABORTED: Chi cho phep chay Spike Test tren localhost, nhan duoc: ${BASE_URL}`);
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
  exec.test.abort("Thieu bien moi truong bat buoc cho Spike Test User Story 3.");
}

export const options = {
  stages: [
    { duration: "5s", target: 5 },
    { duration: "5s", target: 60 },
    { duration: "15s", target: 60 },
    { duration: "10s", target: 5 },
    { duration: "5s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.05"],
    http_req_duration: ["p(95)<1500"],
    checks: ["rate>0.95"],
  },
};

export default function runUs3SpikeScenario() {
  const leaderHeaders = {
    Authorization: `Bearer ${LEADER_TOKEN}`,
    Accept: "application/json",
  };
  const memberHeaders = {
    Authorization: `Bearer ${MEMBER_TOKEN}`,
    Accept: "application/json",
  };

  const responses = http.batch([
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${PARENT_TASK_ID}/?expand=subtasks`,
      null,
      { headers: memberHeaders, tags: { name: "Spike task with subtasks" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${MAIN_PROJECT_ID}/tasks/?page_size=100`,
      null,
      { headers: leaderHeaders, tags: { name: "Spike project backlog" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/`,
      null,
      { headers: memberHeaders, tags: { name: "Spike blocked task" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${BLOCKED_TASK_ID}/activities/?page_size=100`,
      null,
      { headers: memberHeaders, tags: { name: "Spike block activities" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${LINKS_TASK_ID}/github-links/`,
      null,
      { headers: memberHeaders, tags: { name: "Spike task github links" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${LINKS_PROJECT_ID}/github/repository/`,
      null,
      { headers: leaderHeaders, tags: { name: "Spike project repository" } },
    ],
  ]);

  check(responses[0], { "Spike task with subtasks 200": (r) => r.status === 200 });
  check(responses[1], { "Spike project backlog 200": (r) => r.status === 200 });
  check(responses[2], { "Spike blocked task 200": (r) => r.status === 200 });
  check(responses[3], { "Spike block activities 200": (r) => r.status === 200 });
  check(responses[4], { "Spike task github links 200": (r) => r.status === 200 });
  check(responses[5], { "Spike project repository 200": (r) => r.status === 200 });

  sleep(0.2);
}
