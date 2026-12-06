/**
 * Kiểm tra nhanh cấu trúc ZIP của file .xlsx trước khi đưa cho thư viện đọc Excel.
 *
 * Vì sao cần: SheetJS 0.20.3 không kiểm tra việc tìm thấy "End of Central Directory" (EOCD). File
 * .xlsx bị cắt dở không có EOCD nên thư viện đọc số liệu rác, rồi giải nén một luồng deflate đã hết
 * dữ liệu; bộ giải nén thuần JS (`inflate`) đọc quá cuối vùng đệm, nhận về 0 mãi mãi và lặp vô hạn
 * trên luồng giao diện. Kiểm tra này loại file hỏng/cắt dở ngay với thông báo rõ ràng. Nó không thay
 * thế việc cô lập bằng Web Worker: một file có cấu trúc ZIP hợp lệ nhưng luồng nén hỏng vẫn cần
 * worker và thời hạn xử lý (xem `xlsxReader.ts`).
 */

const EOCD_SIGNATURE = 0x06054b50;
const CENTRAL_ENTRY_SIGNATURE = 0x02014b50;
const LOCAL_HEADER_SIGNATURE = 0x04034b50;
const EOCD_MIN_LENGTH = 22;
const MAX_EOCD_COMMENT = 0xffff;
const CENTRAL_ENTRY_FIXED = 46;
const LOCAL_HEADER_FIXED = 30;
const MAX_ENTRIES = 4096;
/** File nhập tối đa 1 MB nên 64 MB sau giải nén (tỷ lệ 64:1) là đủ rộng cho bảng tính thật. */
const MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024;
const ZIP64_MARKER_16 = 0xffff;
const ZIP64_MARKER_32 = 0xffffffff;

function startsWithZipSignature(view: DataView): boolean {
  return view.byteLength >= 4 && view.getUint32(0, true) === LOCAL_HEADER_SIGNATURE;
}

function findEndOfCentralDirectory(view: DataView): number {
  const lowest = Math.max(0, view.byteLength - EOCD_MIN_LENGTH - MAX_EOCD_COMMENT);
  for (let position = view.byteLength - EOCD_MIN_LENGTH; position >= lowest; position -= 1) {
    if (view.getUint32(position, true) === EOCD_SIGNATURE) return position;
  }
  return -1;
}

/**
 * `true` khi dữ liệu không phải ZIP (định dạng khác do thư viện xử lý) hoặc ZIP có cấu trúc nhất
 * quán: có EOCD, thư mục trung tâm nằm trong file, mỗi mục trỏ tới local header và vùng dữ liệu
 * nằm trọn trong file, tổng dung lượng giải nén không vượt ngưỡng.
 */
export function hasConsistentZipContainer(buffer: ArrayBuffer): boolean {
  const view = new DataView(buffer);
  if (!startsWithZipSignature(view)) return true;

  const eocd = findEndOfCentralDirectory(view);
  if (eocd < 0) return false;

  const entryCount = view.getUint16(eocd + 10, true);
  const directorySize = view.getUint32(eocd + 12, true);
  const directoryOffset = view.getUint32(eocd + 16, true);
  // File ≤ 1 MB không cần ZIP64; gặp dấu hiệu ZIP64 thì để worker (có thời hạn) xử lý.
  if (
    entryCount === ZIP64_MARKER_16 ||
    directorySize === ZIP64_MARKER_32 ||
    directoryOffset === ZIP64_MARKER_32
  ) {
    return true;
  }
  if (entryCount === 0 || entryCount > MAX_ENTRIES) return false;
  if (directoryOffset + directorySize > eocd) return false;

  let cursor = directoryOffset;
  let uncompressedTotal = 0;
  for (let index = 0; index < entryCount; index += 1) {
    if (cursor + CENTRAL_ENTRY_FIXED > eocd) return false;
    if (view.getUint32(cursor, true) !== CENTRAL_ENTRY_SIGNATURE) return false;
    const compressedSize = view.getUint32(cursor + 20, true);
    const uncompressedSize = view.getUint32(cursor + 24, true);
    const nameLength = view.getUint16(cursor + 28, true);
    const extraLength = view.getUint16(cursor + 30, true);
    const commentLength = view.getUint16(cursor + 32, true);
    const localOffset = view.getUint32(cursor + 42, true);

    if (compressedSize === ZIP64_MARKER_32 || uncompressedSize === ZIP64_MARKER_32) return true;
    if (localOffset + LOCAL_HEADER_FIXED > directoryOffset) return false;
    if (view.getUint32(localOffset, true) !== LOCAL_HEADER_SIGNATURE) return false;
    const localNameLength = view.getUint16(localOffset + 26, true);
    const localExtraLength = view.getUint16(localOffset + 28, true);
    const dataEnd = localOffset + LOCAL_HEADER_FIXED + localNameLength + localExtraLength + compressedSize;
    if (dataEnd > directoryOffset) return false;

    uncompressedTotal += uncompressedSize;
    if (uncompressedTotal > MAX_UNCOMPRESSED_BYTES) return false;
    cursor += CENTRAL_ENTRY_FIXED + nameLength + extraLength + commentLength;
  }
  return true;
}
