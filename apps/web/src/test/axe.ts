import axe, { type AxeResults } from "axe-core";

/**
 * Chạy axe trên `container` và trả các vi phạm dạng `rule: node` để so sánh dễ đọc.
 * jsdom không có bố cục thật nên bỏ `color-contrast`; `region` bị bỏ vì thành phần được render riêng, ngoài khung trang.
 */
export async function axeViolations(container: Element): Promise<string[]> {
  // axe dò chữ biểu tượng (icon ligature) bằng canvas, mà jsdom không cài; trả `null` là đủ để nó bỏ qua phép dò.
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as HTMLCanvasElement["getContext"];
  const results: AxeResults = await axe.run(container, {
    rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
  });
  return results.violations.flatMap((violation) =>
    violation.nodes.map((node) => `${violation.id}: ${node.target.join(" ")} — ${violation.help}`),
  );
}
