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
const MEMBER_TOKEN = __ENV.MEMBER_TOKEN || "";
const JOINER_TOKEN = __ENV.JOINER_TOKEN || "";
const PROJECT_WORKFLOW_ID = __ENV.PROJECT_WORKFLOW_ID || "";
const WF_TASK_ID = __ENV.WF_TASK_ID || "";

if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
  exec.test.abort(
    `ABORTED: Chi cho phep chay Spike Test tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (!TEACHER_TOKEN || !MEMBER_TOKEN || !JOINER_TOKEN || !PROJECT_WORKFLOW_ID || !WF_TASK_ID) {
  exec.test.abort("Thieu bien moi truong bat buoc cho Spike Test User Story 2.");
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

export default function runUs2SpikeScenario() {
  const memberHeaders = {
    Authorization: `Bearer ${MEMBER_TOKEN}`,
    Accept: "application/json",
  };
  const teacherHeaders = {
    Authorization: `Bearer ${TEACHER_TOKEN}`,
    Accept: "application/json",
  };
  const joinerHeaders = {
    Authorization: `Bearer ${JOINER_TOKEN}`,
    Accept: "application/json",
  };

  const responses = http.batch([
    ["GET", `${BASE_URL}/api/auth/users/me`, null, { headers: memberHeaders, tags: { name: "Spike auth me" } }],
    [
      "GET",
      `${BASE_URL}/api/classroom/classes/`,
      null,
      { headers: teacherHeaders, tags: { name: "Spike teacher classes" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/classroom/classes/`,
      null,
      { headers: joinerHeaders, tags: { name: "Spike student classes" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/me/tasks/?project_id=${PROJECT_WORKFLOW_ID}`,
      null,
      { headers: memberHeaders, tags: { name: "Spike my tasks" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${PROJECT_WORKFLOW_ID}/kanban/`,
      null,
      { headers: memberHeaders, tags: { name: "Spike kanban" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${PROJECT_WORKFLOW_ID}/dashboard/`,
      null,
      { headers: memberHeaders, tags: { name: "Spike dashboard" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/tasks/${WF_TASK_ID}/activities/`,
      null,
      { headers: memberHeaders, tags: { name: "Spike activities" } },
    ],
  ]);

  check(responses[0], { "Spike auth me 200": (r) => r.status === 200 });
  check(responses[1], { "Spike teacher classes 200": (r) => r.status === 200 });
  check(responses[2], { "Spike student classes 200": (r) => r.status === 200 });
  check(responses[3], { "Spike my tasks 200": (r) => r.status === 200 });
  check(responses[4], { "Spike kanban 200": (r) => r.status === 200 });
  check(responses[5], { "Spike dashboard 200": (r) => r.status === 200 });
  check(responses[6], { "Spike activities 200": (r) => r.status === 200 });

  sleep(0.2);
}
