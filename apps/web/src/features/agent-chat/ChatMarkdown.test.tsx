import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ChatMarkdown } from "./ChatMarkdown";

describe("ChatMarkdown", () => {
  it("renders headings, inline formatting, snake_case identifiers, lists, blockquotes, code, and tables", () => {
    const md = [
      "### Tổng quan tiến độ",
      "",
      "Đã kiểm tra qua `get_progress_context` với **50%** hoàn thành và _ưu tiên cao_.",
      "Đừng bỏ qua ~~rủi ro cũ~~.",
      "",
      "> Lưu ý: dữ liệu chỉ tính trong Sprint 1.",
      "",
      "- Mục một",
      "  - Nhánh con `UTASK-1`",
      "- [x] Đã rà soát",
      "- [ ] Chưa khóa",
      "",
      "1. Bước đầu tiên",
      "2. Bước thứ hai",
      "",
      "| Thành viên | Điểm |",
      "| --- | ---: |",
      "| Minh | 8 |",
      "",
      "```json",
      '{"status": "ok"}',
      "```",
    ].join("\n");

    const { container } = render(<ChatMarkdown text={md} />);

    expect(
      screen.getByRole("heading", { level: 3, name: "Tổng quan tiến độ" }),
    ).toBeInTheDocument();
    expect(screen.getByText("get_progress_context").tagName).toBe("CODE");
    expect(screen.getByText("50%").tagName).toBe("STRONG");
    expect(screen.getByText("ưu tiên cao").tagName).toBe("EM");
    expect(screen.getByText("rủi ro cũ").tagName).toBe("DEL");
    expect(
      container.querySelector("blockquote"),
    )?.toHaveTextContent("Lưu ý: dữ liệu chỉ tính trong Sprint 1.");
    expect(screen.getByText("Mục một")).toBeInTheDocument();
    expect(screen.getByText("UTASK-1").tagName).toBe("CODE");
    expect(screen.getByText("Đã rà soát")).toBeInTheDocument();
    expect(screen.getByText("Bước đầu tiên")).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "Điểm" }),
    ).toHaveClass("text-right");
    expect(screen.getByText('{"status": "ok"}')).toBeInTheDocument();
  });

  it("does not turn snake_case underscores inside words into italics", () => {
    const { container } = render(
      <ChatMarkdown text="Gọi get_progress_context và scope_change_reason nhé." />,
    );
    expect(container.querySelector("em")).toBeNull();
    expect(
      screen.getByText("Gọi get_progress_context và scope_change_reason nhé."),
    ).toBeInTheDocument();
  });

  it("[TC_SEC04_001, TC_SEC04_002, TC_SEC04_003, TC_SEC04_004] renders only safe http/https/mailto links and blocks raw HTML, images, and unsafe schemes", () => {
    const md = [
      "Xem [tài liệu](https://example.com/docs) hoặc [XSS](javascript:alert(1)).",
      "Ảnh bị chặn ![logo](https://example.com/a.png).",
      '<img src=x onerror="alert(1)">',
    ].join("\n\n");

    const { container } = render(<ChatMarkdown text={md} />);

    const safeLink = screen.getByRole("link", { name: "tài liệu" });
    expect(safeLink).toHaveAttribute("href", "https://example.com/docs");
    expect(safeLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("link", { name: "XSS" })).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(
      screen.getByText('<img src=x onerror="alert(1)">'),
    ).toBeInTheDocument();
  });

  it("[TC_SEC04_001, TC_SEC04_004] strips or disables script tags, data: URIs, and vbscript: links", () => {
    const md = [
      "<script>alert(1)</script>",
      "Tải [DataPayload](data:text/html,<script>alert(1)</script>) hoặc [VBS](vbscript:msgbox(1)).",
    ].join("\n\n");

    const { container } = render(<ChatMarkdown text={md} />);

    expect(container.querySelector("script")).toBeNull();
    expect(screen.queryByRole("link", { name: "DataPayload" })).toBeNull();
    expect(screen.queryByRole("link", { name: "VBS" })).toBeNull();
    expect(screen.getByText("<script>alert(1)</script>")).toBeInTheDocument();
  });
});
