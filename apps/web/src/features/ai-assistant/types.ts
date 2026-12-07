/** Chế độ hiển thị người dùng chọn; chỉ giá trị này được lưu trong `localStorage`. */
export type AiMode = "docked" | "floating";

/**
 * Cách khung chat thực sự được vẽ, suy từ chế độ và bề rộng cửa sổ (kế hoạch mục 3.1):
 * - `column`: cột cố định bên phải, đẩy nội dung (gắn cạnh, từ 1536px);
 * - `overlay`: lớp phủ phải 25rem + nền mờ (gắn cạnh, 1024–1535px);
 * - `bubble`: cửa sổ nổi góc phải dưới (bong bóng, từ 1024px);
 * - `fullscreen`: toàn màn hình (dưới 1024px, cả hai chế độ).
 */
export type AiSurface = "column" | "overlay" | "bubble" | "fullscreen";
