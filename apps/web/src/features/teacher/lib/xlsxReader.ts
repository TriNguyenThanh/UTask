import { hasConsistentZipContainer } from "./xlsxContainerCheck";
import type { XlsxWorkerReply } from "./xlsxParse";

/** File ≤ 1 MB hợp lệ được đọc trong dưới 1 giây; quá ngưỡng này coi như file hỏng và dừng worker. */
export const XLSX_PARSE_TIMEOUT_MS = 8_000;

export const EXCEL_READ_ERROR =
  "Không đọc được file Excel. Hãy lưu lại file dưới dạng .xlsx hoặc .csv rồi thử lại.";
export const EXCEL_TIMEOUT_ERROR =
  "Không đọc được file Excel vì việc đọc mất quá lâu nên đã bị dừng. Hãy lưu lại file dưới dạng .xlsx hoặc .csv rồi thử lại.";

/**
 * Đọc sheet đầu tiên của file XLSX/XLS/XLSM thành lưới chuỗi.
 *
 * File ZIP không nhất quán (ví dụ bị cắt dở) bị loại ngay trên luồng chính. Phần còn lại được đọc
 * trong Web Worker có thời hạn: file hỏng làm thư viện lặp vô hạn chỉ làm worker bị kết thúc, giao
 * diện không bị treo. Thư viện xlsx (~2 MB) nằm trong gói của worker nên không vào gói chính.
 */
export function readXlsxRows(
  buffer: ArrayBuffer,
  timeoutMs: number = XLSX_PARSE_TIMEOUT_MS,
): Promise<string[][]> {
  if (!hasConsistentZipContainer(buffer)) return Promise.reject(new Error(EXCEL_READ_ERROR));

  return new Promise<string[][]>((resolve, reject) => {
    let worker: Worker;
    try {
      worker = new Worker(new URL("./xlsxWorker.ts", import.meta.url), { type: "module" });
    } catch {
      reject(new Error(EXCEL_READ_ERROR));
      return;
    }

    const timer = setTimeout(() => settle(() => reject(new Error(EXCEL_TIMEOUT_ERROR))), timeoutMs);
    function settle(finish: () => void) {
      clearTimeout(timer);
      worker.terminate();
      finish();
    }

    worker.onmessage = (event: MessageEvent<XlsxWorkerReply>) =>
      settle(() => {
        if (event.data.rows) resolve(event.data.rows);
        else reject(new Error(EXCEL_READ_ERROR));
      });
    worker.onerror = () => settle(() => reject(new Error(EXCEL_READ_ERROR)));
    worker.postMessage(buffer, [buffer]);
  });
}
