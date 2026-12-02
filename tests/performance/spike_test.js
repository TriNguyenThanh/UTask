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
    `ABORTED: Chi cho phep chay Spike Test tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (!AUTH_TOKEN || !PROJECT_ID || !GITHUB_TASK_ID) {
  exec.test.abort("Thieu AUTH_TOKEN, PROJECT_ID hoac GITHUB_TASK_ID trong bien moi truong.");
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

export default function runSpikeScenario() {
  const authHeaders = {
    Authorization: `Bearer ${AUTH_TOKEN}`,
    Accept: "application/json",
  };

  const responses = http.batch([
    [
      "GET",
      `${BASE_URL}/api/work/projects/${PROJECT_ID}/`,
      null,
      { headers: authHeaders, tags: { name: "Spike GET project" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${PROJECT_ID}/tasks/`,
      null,
      { headers: authHeaders, tags: { name: "Spike GET tasks" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${GITHUB_TASK_ID}/?expand=github_links`,
      null,
      { headers: authHeaders, tags: { name: "Spike GET task detail" } },
    ],
  ]);

  check(responses[0], { "Spike project 200": (r) => r.status === 200 });
  check(responses[1], { "Spike tasks 200": (r) => r.status === 200 });
  check(responses[2], { "Spike task detail 200": (r) => r.status === 200 });

  sleep(0.2);
}
