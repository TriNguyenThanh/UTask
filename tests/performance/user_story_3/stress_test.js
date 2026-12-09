import { sleep } from "k6";

import { createSubtask, requireLocalEnvironment, runSequentialReads } from "./shared.js";

requireLocalEnvironment("Stress Test User Story 3");

// Tăng tải theo bậc thang để quan sát ngưỡng bão hòa của đường đọc và đường ghi.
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

export default function runUs3StressScenario() {
  runSequentialReads("Stress");

  // Đường ghi chạy thưa hơn Load Test vì số VU cao gấp ba lần.
  if (__VU <= 6 && __ITER % 15 === 0) {
    createSubtask("Stress");
  }

  sleep(0.2);
}
