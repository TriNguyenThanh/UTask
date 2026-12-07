import { normalizeVietnamese } from "@/features/ai-assistant/lib/normalizeVietnamese";
import { DESTINATIONS, type DestinationEntry, type FocusTargetId } from "@/features/ai-assistant/navigation/destinations";
import type { NavigationIntent } from "@/features/ai-assistant/types";

/** `command`: người dùng ra lệnh ("mở bảng công việc"). `question`: hỏi vị trí hoặc gọi tên, chỉ hiện thẻ "Đi đến". */
export type IntentMode = "command" | "question";

export type IntentMatch =
  | { kind: "negated" }
  | { kind: "none" }
  | { kind: "match"; mode: IntentMode; intent: NavigationIntent };

/** Cụm phủ định (đã bỏ dấu). Kiểm TRƯỚC khi khớp từ khóa: "đừng mở Kanban" không bao giờ được điều hướng. */
const NEGATIONS = ["dung mo", "khong mo", "khong can mo", "thoi khong", "huy mo", "bo qua", "dung chuyen"];
const QUESTION_MARKERS = ["o dau", "cho nao", "lam sao", "lam the nao", "nhu the nao", "o trang nao"];
/** Câu hỏi về nội dung ("Backlog là gì?"): thuộc phần hỏi đáp, không phải điều hướng, trừ khi có động từ lệnh. */
const INFO_MARKERS = ["la gi", "lam gi", "hoat dong", "dung de", "nghia la", "khac nhau"];
/** Từ đệm hai đầu của tên dự án/lớp ("dự án Thư viện giúp mình"). */
const NAME_FILLERS: readonly string[] = ["giup", "minh", "toi", "nhe", "nha", "di", "voi", "a", "cua", "o", "trong", "ra"];

/** Động từ lệnh. Kiểm trên chữ gốc (còn dấu) để "mô tả" không bị nhầm là "mở"; bản không dấu chỉ để người gõ không dấu. */
const COMMAND_VERB =
  /(?<![\p{L}\p{N}])(?:mở|mo|đi tới|di toi|đi đến|di den|vào|vao|chuyển tới|chuyen toi|chuyển đến|chuyen den|đưa tôi tới|dua toi toi|xem)(?![\p{L}\p{N}])/u;
const ISSUE_KEY = /(?<![A-Za-z0-9])[A-Z][A-Z0-9]+-\d+(?![A-Za-z0-9])/;
const MIN_NAME_LENGTH = 2;

/** Bỏ dấu, thay mọi ký tự không phải chữ/số bằng một khoảng trắng và bọc hai đầu để khớp trọn từ. */
function prepare(input: string): string {
  return ` ${normalizeVietnamese(input).replace(/[^a-z0-9]+/g, " ").trim()} `;
}

function containsPhrase(prepared: string, phrase: string): boolean {
  return prepared.includes(` ${phrase} `);
}

interface KeywordHit {
  entry: DestinationEntry;
  phrase: string;
  focusTarget?: FocusTargetId;
}

/** Cụm từ khóa dài nhất thắng. Hai đích khác nhau cùng dài nhất là mơ hồ: không đoán, coi như không khớp. */
function findDestination(prepared: string): KeywordHit | null {
  let best: KeywordHit | null = null;
  let ambiguous = false;
  for (const entry of DESTINATIONS) {
    const phrases: [string, FocusTargetId | undefined][] = [
      ...entry.keywords.map((phrase): [string, undefined] => [phrase, undefined]),
      ...Object.entries(entry.focusKeywords ?? {}),
    ];
    for (const [phrase, focusTarget] of phrases) {
      if (!containsPhrase(prepared, phrase)) continue;
      if (!best || phrase.length > best.phrase.length) {
        best = { entry, phrase, focusTarget };
        ambiguous = false;
      } else if (phrase.length === best.phrase.length && entry.id !== best.entry.id) {
        ambiguous = true;
      }
    }
  }
  return ambiguous ? null : best;
}

/** Thay cụm từ khóa đã khớp bằng từ neo ("dự án"/"lớp") nếu cụm kết thúc bằng nó, để còn đọc được tên đứng sau. */
function maskKeyword(prepared: string, phrase: string): string {
  const anchor = /(?:^| )(du an|lop)$/.exec(phrase)?.[1] ?? "";
  return prepared.replace(` ${phrase} `, ` ${anchor} `).replace(/\s+/g, " ").trim();
}

function isNameAfterAnchor(prepared: string, phrase: string): boolean {
  return prepared.includes(` du an ${phrase} `) || prepared.includes(` lop ${phrase} `);
}

function cleanName(candidate: string): string {
  let text = ` ${candidate} `;
  for (const marker of [...QUESTION_MARKERS, ...INFO_MARKERS]) text = text.replace(` ${marker} `, " ");
  const tokens = text.split(" ").filter(Boolean);
  while (tokens.length > 0 && NAME_FILLERS.includes(tokens[0])) tokens.shift();
  while (tokens.length > 0 && NAME_FILLERS.includes(tokens[tokens.length - 1])) tokens.pop();
  return tokens.join(" ");
}

/** Đọc "dự án này" / "dự án <tên>" (hoặc "lớp ...") sau khi đã che cụm từ khóa. Trả `current`, một tên (đã bỏ dấu) hoặc `null`. */
function readReference(masked: string, anchor: "du an" | "lop"): string | null {
  if (new RegExp(`(?:^| )${anchor} nay(?: |$)`).test(masked)) return "current";
  const match = new RegExp(`(?:^| )${anchor} (.+)$`).exec(masked);
  if (!match) return null;
  const name = cleanName(match[1]);
  return name.length >= MIN_NAME_LENGTH ? name : null;
}

/**
 * Nhận dạng ý định điều hướng theo luật (không LLM). Không bao giờ dựng URL: chỉ trả `destinationId` trong registry cùng
 * các tham chiếu thô (tên, "current", mã công việc) để resolver đối chiếu với dữ liệu thật.
 */
export function matchIntent(input: string): IntentMatch {
  const prepared = prepare(input);
  if (NEGATIONS.some((phrase) => containsPhrase(prepared, phrase))) return { kind: "negated" };

  const hasVerb = COMMAND_VERB.test(input.toLowerCase().normalize("NFC"));
  const isQuestion = input.includes("?") || QUESTION_MARKERS.some((phrase) => containsPhrase(prepared, phrase));
  const isInfo = INFO_MARKERS.some((phrase) => containsPhrase(prepared, phrase));
  if (isInfo && !hasVerb) return { kind: "none" };

  const keywordHit = findDestination(prepared);
  // "mở dự án Kanban": từ khóa đứng ngay sau từ neo là tên dự án/lớp, không phải trang Kanban của dự án hiện tại.
  const hit = keywordHit && !isNameAfterAnchor(prepared, keywordHit.phrase) ? keywordHit : null;
  const masked = hit ? maskKeyword(prepared, hit.phrase) : prepared.trim();
  const project = readReference(masked, "du an");
  const course = readReference(masked, "lop");
  const issueKey = ISSUE_KEY.exec(input)?.[0];

  let destinationId = hit?.entry.id;
  if (issueKey && (!destinationId || destinationId === "projectBoard" || destinationId === "projectBacklog")) {
    // Deep link công việc luôn mở ở bảng công việc (kế hoạch mục 7.5).
    destinationId = "projectBoard";
  }
  if (!destinationId) {
    // Không có từ khóa trang nhưng gọi đích danh dự án/lớp ("mở dự án Thư viện") và có lệnh hoặc câu hỏi rõ ràng.
    if (!hasVerb && !isQuestion) return { kind: "none" };
    if (project) destinationId = "projectBoard";
    else if (course) destinationId = "teacherCourseOverview";
    else return { kind: "none" };
  }

  const rawParams: Record<string, string> = {};
  if (project) rawParams.project = project;
  if (course) rawParams.course = course;
  if (issueKey && destinationId === "projectBoard") rawParams.issueKey = issueKey;

  const intent: NavigationIntent = { destinationId, rawParams };
  if (hit?.focusTarget && hit.entry.id === destinationId) intent.focusTarget = hit.focusTarget;
  return { kind: "match", mode: hasVerb && !isQuestion ? "command" : "question", intent };
}
