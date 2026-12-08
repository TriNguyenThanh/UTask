const KEY = "utask.github.return";

/** Nhớ trang đang đứng trước khi sang GitHub để callback đưa người dùng về đúng chỗ. Chỉ nhận đường dẫn nội bộ. */
export function rememberGitHubReturnPath(path: string): void {
  if (path.startsWith("/") && !path.startsWith("//")) sessionStorage.setItem(KEY, path);
}

/** Đọc rồi xóa; `fallback` khi chưa nhớ gì. */
export function takeGitHubReturnPath(fallback: string): string {
  const path = sessionStorage.getItem(KEY);
  sessionStorage.removeItem(KEY);
  return path && path.startsWith("/") && !path.startsWith("//") ? path : fallback;
}
