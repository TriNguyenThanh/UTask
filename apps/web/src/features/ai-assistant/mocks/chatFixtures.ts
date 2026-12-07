import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";

/** Từ khóa (đã bỏ dấu) làm adapter giả lập báo lỗi ở lần gửi đầu, để thử giao diện lỗi và nút "Thử lại". */
export const FAILURE_KEYWORD = "thu loi";

export const FALLBACK_REPLY =
  "Mình chưa hiểu rõ ý bạn. Bạn có thể hỏi về sprint, backlog, bảng công việc, hoặc thử một gợi ý bên dưới.";

interface ReplyRule {
  /** Các cụm đã bỏ dấu; chỉ cần khớp một cụm. */
  keywords: readonly string[];
  reply: (context: AiPageContext | null) => string;
}

/** Kịch bản trả lời có sẵn, kiểm theo thứ tự: luật đầu tiên khớp thì dùng. */
export const REPLY_RULES: readonly ReplyRule[] = [
  {
    keywords: ["dang o dau", "trang nay", "toi o dau"],
    reply: (context) => `Bạn đang ở ${context?.displayLabel ?? "UTask"}.`,
  },
  {
    keywords: ["ban la ai", "ban lam duoc gi", "giup duoc gi"],
    reply: () =>
      "Mình là trợ lý UTask. Hiện mình trả lời các câu hỏi cơ bản về cách làm việc trong dự án và đang chạy ở bản thử nghiệm, nên chỉ có các câu trả lời mẫu.",
  },
  {
    keywords: ["sprint"],
    reply: () =>
      "Sprint là một chu kỳ làm việc có thời hạn cố định, thường từ một đến bốn tuần.\n\nĐầu sprint nhóm chọn các công việc sẽ làm; cuối sprint nhóm xem lại những gì đã xong và rút kinh nghiệm.",
  },
  {
    keywords: ["backlog"],
    reply: () =>
      "Backlog là danh sách các công việc chưa thực hiện của dự án, sắp theo mức ưu tiên.\n\nKhi bắt đầu một sprint, nhóm lấy các công việc ở đầu backlog đưa vào sprint đó.",
  },
  {
    keywords: ["bang cong viec", "kanban"],
    reply: () =>
      "Bảng công việc chia công việc thành các cột theo trạng thái, ví dụ Cần làm, Đang làm, Hoàn thành.\n\nBạn kéo thẻ từ cột này sang cột khác khi công việc tiến triển.",
  },
  {
    keywords: ["cam on"],
    reply: () => "Rất vui được giúp bạn. Bạn cần gì thêm cứ hỏi nhé.",
  },
  {
    keywords: ["xin chao", "chao ban", "chao tro ly", "hello"],
    reply: () => "Xin chào! Mình có thể giải thích về sprint, backlog, bảng công việc cho bạn.",
  },
];

/** Trả lời khi câu có phủ định ("đừng mở Kanban"): không điều hướng, hỏi lại ý người dùng. */
export const NEGATION_REPLY = 'Mình chưa rõ bạn muốn gì. Nếu cần, bạn nói "mở <tên trang>" nhé.';

/**
 * Gợi ý nhanh hiện ở hội thoại trống, lọc theo trang đang mở: ngoài dự án thì mở danh sách dự án và bàn làm việc,
 * trong dự án thì mở bảng công việc và thành viên, giảng viên có thêm lớp phụ trách. Sau đó là vài câu hỏi đáp.
 */
export function getQuickSuggestions(
  context: AiPageContext | null,
  options: { canUseTeacherSpace: boolean; workEnabled: boolean },
): string[] {
  const suggestions =
    context?.pageType === "project"
      ? ["Mở bảng công việc", options.workEnabled ? "Xem thành viên dự án này" : "Mở backlog"]
      : ["Mở danh sách dự án", "Mở bàn làm việc của tôi"];
  if (options.canUseTeacherSpace) suggestions.push("Mở lớp phụ trách");
  suggestions.push("Sprint là gì?", "Tôi đang ở đâu?");
  return suggestions;
}
