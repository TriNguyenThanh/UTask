/** Đặt bề rộng cửa sổ giả lập (jsdom mặc định 1024px). Nhớ đặt lại trong `afterEach`. */
export function setViewportWidth(width: number) {
  Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: width });
}
