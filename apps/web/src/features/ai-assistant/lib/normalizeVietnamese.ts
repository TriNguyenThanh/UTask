/**
 * Đưa câu tiếng Việt về dạng so khớp: chữ thường, bỏ dấu, `đ` thành `d`, gộp khoảng trắng.
 * Người dùng gõ "bảng công việc", "bang cong viec" hay "BẢNG  CÔNG VIỆC" đều cho cùng kết quả.
 */
export function normalizeVietnamese(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/đ/g, "d")
    .replace(/\s+/g, " ")
    .trim();
}
