import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as XLSX from "xlsx";

import { validateRowsFromRecords } from "@/features/teacher/lib/csvImport";
import { hasConsistentZipContainer } from "@/features/teacher/lib/xlsxContainerCheck";
import { InlineXlsxWorker as InlineWorker } from "@/test/inlineXlsxWorker";
import {
  EXCEL_READ_ERROR,
  EXCEL_TIMEOUT_ERROR,
  XLSX_PARSE_TIMEOUT_MS,
  readXlsxRows,
} from "@/features/teacher/lib/xlsxReader";

/** Worker không bao giờ trả lời, như khi thư viện lặp vô hạn trong worker. */
class HangingWorker extends InlineWorker {
  override postMessage() {}
}

function buildXlsx(sheet: string, aoa: string[][]): ArrayBuffer {
  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, XLSX.utils.aoa_to_sheet(aoa), sheet);
  return XLSX.write(workbook, { type: "array", bookType: "xlsx" });
}

beforeEach(() => {
  InlineWorker.created = [];
  vi.stubGlobal("Worker", InlineWorker);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("readXlsxRows", () => {
  it("reads an xlsx buffer through a worker and terminates it", async () => {
    const buffer = buildXlsx("Sheet1", [
      ["email", "student_id"],
      ["a@x.vn", "20210001"],
      ["b@x.vn", "20210002"],
    ]);
    const rows = await readXlsxRows(buffer);
    expect(rows).toEqual([
      ["email", "student_id"],
      ["a@x.vn", "20210001"],
      ["b@x.vn", "20210002"],
    ]);
    expect(InlineWorker.created).toHaveLength(1);
    expect(InlineWorker.created[0].terminated).toBe(true);
  });

  it("keeps Vietnamese names and leading-zero student numbers readable end to end", async () => {
    const buffer = buildXlsx("DS", [
      ["MSSV", "Email", "Họ đệm", "Tên"],
      ["00123456", "an@x.vn", "Nguyễn Thị Ánh", "Tuyết"],
      ["", "", "", ""],
      ["20210002", "bad-email", "", ""],
    ]);
    const result = validateRowsFromRecords("ds.xlsx", await readXlsxRows(buffer));
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.preview.rows[0]).toMatchObject({
      studentId: "00123456",
      email: "an@x.vn",
      firstName: "Tuyết",
      lastName: "Nguyễn Thị Ánh",
    });
    expect(result.preview.readyCount).toBe(1);
    expect(result.preview.errorCount).toBe(1);
    expect(result.preview.rows[1].issues[0].code).toBe("invalid-email");
  });

  it("refuses a truncated xlsx before any worker or parser runs", async () => {
    const full = new Uint8Array(buildXlsx("S", [["email"], ["a@x.vn"]]));
    for (const cut of [4, 30, 120, Math.floor(full.length / 2), full.length - 1]) {
      const truncated = full.slice(0, cut).buffer;
      await expect(readXlsxRows(truncated)).rejects.toThrow(EXCEL_READ_ERROR);
    }
    expect(InlineWorker.created).toHaveLength(0);
  });

  it("refuses a zip whose central directory points outside the file", async () => {
    const bytes = new Uint8Array(buildXlsx("S", [["email"], ["a@x.vn"]]));
    const view = new DataView(bytes.buffer);
    let eocd = bytes.length - 22;
    while (view.getUint32(eocd, true) !== 0x06054b50) eocd -= 1;
    view.setUint32(eocd + 16, bytes.length, true); // central directory offset beyond the file
    await expect(readXlsxRows(bytes.buffer)).rejects.toThrow(EXCEL_READ_ERROR);
  });

  it("maps a parser failure inside the worker to the same readable message", async () => {
    const notExcel = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3, 4]).buffer;
    await expect(readXlsxRows(notExcel)).rejects.toThrow(EXCEL_READ_ERROR);
    // Dữ liệu không phải zip qua được bước kiểm tra cấu trúc nên phải do worker từ chối.
    expect(InlineWorker.created).toHaveLength(1);
    expect(InlineWorker.created[0].terminated).toBe(true);
  });

  it("stops a worker that never answers and reports a readable timeout", async () => {
    vi.stubGlobal("Worker", HangingWorker);
    vi.useFakeTimers();
    const buffer = buildXlsx("S", [["email"], ["a@x.vn"]]);
    const pending = readXlsxRows(buffer);
    const assertion = expect(pending).rejects.toThrow(EXCEL_TIMEOUT_ERROR);
    await vi.advanceTimersByTimeAsync(XLSX_PARSE_TIMEOUT_MS);
    await assertion;
    expect(InlineWorker.created[0].terminated).toBe(true);
  });

  it("rejects instead of throwing when the worker cannot be created", async () => {
    vi.stubGlobal(
      "Worker",
      class {
        constructor() {
          throw new Error("blocked");
        }
      },
    );
    const buffer = buildXlsx("S", [["email"], ["a@x.vn"]]);
    await expect(readXlsxRows(buffer)).rejects.toThrow(EXCEL_READ_ERROR);
  });
});

describe("hasConsistentZipContainer", () => {
  it("accepts a real workbook and non-zip data, and refuses a zip bomb declaration", async () => {
    const real = buildXlsx("S", [["email"], ["a@x.vn"]]);
    expect(hasConsistentZipContainer(real)).toBe(true);
    expect(hasConsistentZipContainer(new TextEncoder().encode("email\nx@y.vn").buffer)).toBe(true);

    const bytes = new Uint8Array(real.slice(0));
    const view = new DataView(bytes.buffer);
    let eocd = bytes.length - 22;
    while (view.getUint32(eocd, true) !== 0x06054b50) eocd -= 1;
    const entry = view.getUint32(eocd + 16, true);
    view.setUint32(entry + 24, 0x7fffffff, true); // first entry claims ~2 GB uncompressed
    expect(hasConsistentZipContainer(bytes.buffer)).toBe(false);
  });
});
