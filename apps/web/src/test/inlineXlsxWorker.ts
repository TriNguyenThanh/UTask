import { parseFirstSheet, type XlsxWorkerReply } from "@/features/teacher/lib/xlsxParse";

/**
 * jsdom không có `Worker`. Bản giả này chạy đúng hàm `parseFirstSheet` mà `xlsxWorker.ts` gọi,
 * để test của luồng đọc XLSX không phụ thuộc trình duyệt thật. Cô lập tiến trình và thời hạn
 * xử lý được kiểm chứng bằng E2E trên trình duyệt thật.
 */
export class InlineXlsxWorker {
  static created: InlineXlsxWorker[] = [];
  onmessage: ((event: MessageEvent<XlsxWorkerReply>) => void) | null = null;
  onerror: (() => void) | null = null;
  terminated = false;

  constructor(readonly url: URL) {
    InlineXlsxWorker.created.push(this);
  }

  postMessage(buffer: ArrayBuffer) {
    let rows: string[][] | null;
    try {
      rows = parseFirstSheet(buffer);
    } catch {
      rows = null;
    }
    queueMicrotask(() => this.onmessage?.({ data: { rows } } as MessageEvent<XlsxWorkerReply>));
  }

  terminate() {
    this.terminated = true;
  }
}
