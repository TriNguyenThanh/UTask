import { read, utils } from "xlsx";

/** Kết quả worker gửi về: `rows` là `null` khi thư viện không đọc được file. */
export type XlsxWorkerReply = { rows: string[][] | null };

/**
 * Đọc sheet đầu tiên của file Excel thành lưới chuỗi. Chạy đồng bộ và có thể chiếm CPU lâu với
 * file hỏng, vì vậy chỉ gọi trong `xlsxWorker.ts`, không gọi trên luồng giao diện.
 */
export function parseFirstSheet(buffer: ArrayBuffer): string[][] | null {
  const workbook = read(buffer, { type: "array" });
  const sheetName = workbook.SheetNames[0];
  if (!sheetName) return null;
  return utils.sheet_to_json<string[]>(workbook.Sheets[sheetName], { header: 1, raw: false, defval: "" });
}
