import { parseFirstSheet, type XlsxWorkerReply } from "./xlsxParse";

// Web Worker: giữ việc giải nén/đọc file Excel ra khỏi luồng giao diện. Nếu file hỏng làm thư viện
// lặp vô hạn, luồng chính vẫn phản hồi và `xlsxReader.ts` kết thúc worker khi hết thời hạn.
self.addEventListener("message", (event: MessageEvent<ArrayBuffer>) => {
  let reply: XlsxWorkerReply;
  try {
    reply = { rows: parseFirstSheet(event.data) };
  } catch {
    reply = { rows: null };
  }
  self.postMessage(reply);
});
