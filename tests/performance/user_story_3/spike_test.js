import { sleep } from "k6";

import { requireLocalEnvironment, runBatchedReads } from "./shared.js";

requireLocalEnvironment("Spike Test User Story 3");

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
  // Chỉ đọc, gửi song song để tạo đỉnh tải tức thời mà không đổi dữ liệu.
  runBatchedReads("Spike");
  sleep(0.2);
}
