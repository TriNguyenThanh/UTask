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
const MEMBER_ID = __ENV.MEMBER_ID || "";
const PROJECT_CREATE_ID = __ENV.PROJECT_CREATE_ID || "";
const PROJECT_WORKFLOW_ID = __ENV.PROJECT_WORKFLOW_ID || "";

if (!/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(BASE_URL)) {
  exec.test.abort(
    `ABORTED: Chi cho phep chay Stress Test tren localhost, nhan duoc: ${BASE_URL}`,
  );
}
if (!TEACHER_TOKEN || !LEADER_TOKEN || !MEMBER_TOKEN || !MEMBER_ID || !PROJECT_CREATE_ID || !PROJECT_WORKFLOW_ID) {
  exec.test.abort("Thieu bien moi truong bat buoc cho Stress Test User Story 2.");
}

// Progressive step-ramp stress profile to observe saturation behavior across domains.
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

export default function runUs2StressScenario() {
  const memberHeaders = { Authorization: `Bearer ${MEMBER_TOKEN}`, Accept: "application/json" };
  const teacherHeaders = { Authorization: `Bearer ${TEACHER_TOKEN}`, Accept: "application/json" };

  const batch = http.batch([
    ["GET", `${BASE_URL}/api/classroom/classes/`, null, { headers: teacherHeaders, tags: { name: "Stress classes" } }],
    [
      "GET",
      `${BASE_URL}/api/work/me/tasks/?project_id=${PROJECT_WORKFLOW_ID}`,
      null,
      { headers: memberHeaders, tags: { name: "Stress my tasks" } },
    ],
    [
      "GET",
      `${BASE_URL}/api/work/projects/${PROJECT_WORKFLOW_ID}/dashboard/`,
      null,
      { headers: memberHeaders, tags: { name: "Stress dashboard" } },
    ],
  ]);

  check(batch[0], { "Stress classes 200": (r) => r.status === 200 });
  check(batch[1], { "Stress my tasks 200": (r) => r.status === 200 });
  check(batch[2], { "Stress dashboard 200": (r) => r.status === 200 });

  if (__VU <= 5 && __ITER % 12 === 0) {
    const createRes = http.post(
      `${BASE_URL}/api/work/projects/${PROJECT_CREATE_ID}/tasks/`,
      JSON.stringify({
        title: `Stress US2 Task VU${__VU}-${__ITER}`,
        priority: "HIGH",
        story_points: 2,
        due_date: "2027-06-30",
        assignee_ids: [MEMBER_ID],
      }),
      {
        headers: {
          Authorization: `Bearer ${LEADER_TOKEN}`,
          Accept: "application/json",
          "Content-Type": "application/json",
          "Idempotency-Key": uuid4(),
        },
        tags: { name: "Stress POST create task" },
      },
    );
    check(createRes, { "Stress create task 201": (r) => r.status === 201 });
  }

  sleep(0.2);
}
