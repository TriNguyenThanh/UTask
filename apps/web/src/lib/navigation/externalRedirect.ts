/** Chuyển cả trang sang địa chỉ ngoài (ví dụ GitHub). Tách riêng để test thay thế được. */
export function redirectToExternal(url: string): void {
  window.location.assign(url);
}
