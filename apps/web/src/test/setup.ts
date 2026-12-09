import "@testing-library/jest-dom/vitest";

import { cleanup, configure } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach, vi } from "vitest";

import { handlersForScenario, server } from "@/mocks/server";

// Các route dùng dynamic import() nên lần tải đầu trong Vitest có thể vượt ngưỡng mặc định 1000ms.
configure({ asyncUtilTimeout: 5000 });

// jsdom thiếu ResizeObserver; Radix Checkbox nằm trong <form> đo kích thước nút bằng nó.
globalThis.ResizeObserver ??= class {
  observe() {
    /* jsdom stub */
  }
  unobserve() {
    /* jsdom stub */
  }
  disconnect() {
    /* jsdom stub */
  }
};

// jsdom thiếu `matchMedia` và `scrollIntoView`; trợ lý dùng cả hai khi đưa người dùng tới một khu vực của trang.
window.matchMedia ??= (query: string) => ({
  matches: false,
  media: query,
  onchange: null,
  addEventListener() {},
  removeEventListener() {},
  addListener() {},
  removeListener() {},
  dispatchEvent: () => false,
});
Element.prototype.scrollIntoView ??= function scrollIntoView() {};

beforeAll(() => server.listen({ onUnhandledFrame: "error" }));
beforeEach(() => {
  vi.stubEnv("VITE_ENABLE_MOCKS", "true");
  // Test không phụ thuộc `.env.local` của từng máy; test nào cần dịch vụ thật tự stub lại.
  vi.stubEnv("VITE_REAL_SERVICES", "");
  // Handler dựng lúc import hoặc ở afterEach (sau khi test tự `unstubAllEnvs`) có thể đã đọc `.env.local`; dựng lại theo env đã xóa.
  server.resetHandlers(...handlersForScenario());
});
/** jsdom giữ cookie giữa các test; phiên khôi phục từ cookie của test trước sẽ làm test sau lệch. */
function clearCookies() {
  for (const entry of document.cookie.split("; ")) {
    document.cookie = `${entry.split("=")[0]}=; Max-Age=0; Path=/`;
  }
}

afterEach(() => {
  cleanup();
  clearCookies();
  server.resetHandlers(...handlersForScenario());
  vi.unstubAllEnvs();
});
afterAll(() => server.close());
