import { check, sleep } from "k6";

import {
  createSubtask,
  readBlockedTask,
  requireLocalEnvironment,
  runSequentialReads,
  toggleBlockState,
} from "./shared.js";

requireLocalEnvironment("Load Test User Story 3");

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

export function setup() {
  // Trạng thái chặn ban đầu quyết định teardown có phải khôi phục hay không.
  const response = readBlockedTask("Load setup blocked task");
  if (response.status !== 200) {
    throw new Error(`Setup doc cong viec chan that bai: status=${response.status}`);
  }
  return { startsBlocked: Boolean(response.json("data.is_blocked")) };
}

export default function runUs3LoadScenario() {
  runSequentialReads("Load");

  // Đường ghi chạy thưa trên một phần VU để không che lấp số đo của đường đọc.
  if (__VU <= 4 && __ITER % 10 === 0) {
    createSubtask("Load");
  }

  // Chỉ VU 1 đổi trạng thái chặn, tuần tự, để không tranh chấp expected_version.
  if (__VU === 1 && __ITER % 10 === 0) {
    const current = readBlockedTask("Load GET task version");
    if (current.status === 200) {
      const response = toggleBlockState(
        current.json("data"),
        `Cho ket qua kiem thu hieu nang ${__ITER}`,
        "Load",
      );
      check(response, { "Load doi trang thai chan 200": (r) => r.status === 200 });
    }
  }

  sleep(0.25);
}

export function teardown(data) {
  // Trả công việc về đúng trạng thái chặn ban đầu để lần chạy sau lặp lại được.
  const current = readBlockedTask("Load teardown blocked task");
  if (current.status !== 200) {
    return;
  }
  const task = current.json("data");
  if (Boolean(task.is_blocked) === data.startsBlocked) {
    return;
  }
  toggleBlockState(task, "Khoi phuc trang thai sau kiem thu hieu nang", "Load teardown");
}
