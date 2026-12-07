import type { AiPageContext } from "@/features/ai-assistant/context/pageContext";
import {
  isUsableCourseEntry,
  type CourseDirectoryEntry,
  type CourseDirectorySnapshot,
} from "@/features/ai-assistant/data/courseDirectory";
import {
  isUsableProjectEntry,
  type ProjectDirectoryEntry,
  type ProjectDirectorySnapshot,
} from "@/features/ai-assistant/data/projectDirectory";
import { normalizeVietnamese } from "@/features/ai-assistant/lib/normalizeVietnamese";
import {
  getDestination,
  type DestinationEntry,
  type DestinationId,
  type FocusTargetId,
} from "@/features/ai-assistant/navigation/destinations";
import type { ChoiceOption, NavigationIntent } from "@/features/ai-assistant/types";
import type { AuthUser } from "@/features/auth/types";
import { isSafeInternalPath } from "@/lib/navigation/safeInternalPath";

/** Mọi thứ resolver cần biết. Đọc một lần lúc giải: resolver không gọi hook và không gọi mạng. */
export interface ResolverEnv {
  user: AuthUser | null | undefined;
  /** Trang đang đứng (hoặc ảnh chụp lúc gửi, khi giải kết quả của một yêu cầu bất đồng bộ). */
  context: AiPageContext;
  projects: ProjectDirectorySnapshot;
  courses: CourseDirectorySnapshot;
  workEnabled: boolean;
  integrationsEnabled: boolean;
  /** `isAiAvailable()`: khối rủi ro dự án chỉ có khi AI và Work cùng thật hoặc cùng mẫu. */
  aiAvailable: boolean;
}

export interface ReadyResolution {
  status: "ready";
  destinationId: DestinationId;
  /** Tên đích đến, ví dụ "Bảng công việc". */
  label: string;
  /** Tên kèm dự án/lớp khi biết, ví dụ "Bảng công việc dự án Thư viện". */
  displayLabel: string;
  /** Đường dẫn nội bộ do registry dựng từ mã đã xác minh. */
  path: string;
  focusTarget?: FocusTargetId;
  /** Mã đã xác minh (`projectId`/`courseId`). Thẻ hành động đóng chúng vào ý định để không đổi đích khi trang đổi. */
  pinned: Readonly<Record<string, string>>;
}

export type Resolution =
  | ReadyResolution
  | { status: "needs_selection"; message: string; options: ChoiceOption[] }
  | { status: "needs_context" | "forbidden" | "unavailable" | "not_found" | "stale_context"; message: string };

const MAX_CHOICES = 6;
const ISSUE_KEY_EXACT = /^[A-Z][A-Z0-9]+-\d+$/;

export const NOT_FOUND_MESSAGE =
  "Mình chưa hiểu yêu cầu này. Hiện mình giúp được: mở bàn làm việc, danh sách dự án, bảng công việc, backlog, thông tin dự án, thông báo và cài đặt tài khoản.";
const NO_PROJECT_MESSAGE = "Bạn đang không ở trong dự án nào. Mở một dự án rồi hỏi lại giúp mình.";
const NO_COURSE_MESSAGE = "Bạn đang không ở trong lớp nào. Mở một lớp rồi hỏi lại giúp mình.";
const PROJECTS_LOADING_MESSAGE = "Mình đang tải danh sách dự án, bạn thử lại sau vài giây nhé.";
const COURSES_LOADING_MESSAGE = "Mình đang tải danh sách lớp, bạn thử lại sau vài giây nhé.";

const forbiddenMessage = (label: string) => `Bạn không có quyền mở ${label}.`;
const unavailableMessage = (label: string) => `Phần ${label} chưa bật trong phiên bản này.`;

function matchesName(candidate: string, query: string): "exact" | "partial" | null {
  const normalized = normalizeVietnamese(candidate);
  if (normalized === query) return "exact";
  return normalized.includes(query) ? "partial" : null;
}

/** Khớp tốt nhất: nếu có đúng khớp thì chỉ xét các mục khớp đúng, nếu không mới xét khớp một phần. Bỏ trùng mã. */
function bestMatches<T>(entries: readonly T[], idOf: (entry: T) => string, namesOf: (entry: T) => string[], query: string): T[] {
  const exact: T[] = [];
  const partial: T[] = [];
  const seen: string[] = [];
  for (const entry of entries) {
    const id = idOf(entry);
    if (seen.includes(id)) continue;
    const kinds = namesOf(entry).map((name) => matchesName(name, query));
    if (kinds.includes("exact")) exact.push(entry);
    else if (kinds.includes("partial")) partial.push(entry);
    else continue;
    seen.push(id);
  }
  return exact.length > 0 ? exact : partial;
}

interface ResolvedProject {
  projectId: string;
  name: string | undefined;
  role: "LEADER" | "MEMBER" | null | undefined;
}

type ProjectLookup = { ok: true; project: ResolvedProject } | { ok: false; resolution: Resolution };

function projectOption(entry: ProjectDirectoryEntry, intent: NavigationIntent): ChoiceOption {
  const label = entry.projectKey ? `${entry.name} (${entry.projectKey})` : entry.name;
  return { label, intent: { ...intent, rawParams: { ...intent.rawParams, projectId: entry.projectId } } };
}

function lookupProject(intent: NavigationIntent, env: ResolverEnv): ProjectLookup {
  const { projectId, project: reference } = intent.rawParams;
  const fail = (resolution: Resolution): ProjectLookup => ({ ok: false, resolution });
  const usable = env.projects.entries.filter(isUsableProjectEntry);

  // Mã đã xác minh (từ thẻ hoặc lựa chọn): vẫn phải là dự án của trang đang mở hoặc còn trong danh sách đã tải.
  if (projectId) {
    const { context } = env;
    if (context.pageType === "project" && context.projectId === projectId) {
      return { ok: true, project: { projectId, name: context.projectName, role: context.projectRole } };
    }
    if (env.projects.status !== "ready") return fail({ status: "needs_context", message: PROJECTS_LOADING_MESSAGE });
    const entry = usable.find((candidate) => candidate.projectId === projectId);
    if (!entry) return fail({ status: "not_found", message: NOT_FOUND_MESSAGE });
    return { ok: true, project: { projectId: entry.projectId, name: entry.name, role: entry.myRole } };
  }

  if (!reference || reference === "current") {
    const { context } = env;
    if (context.pageType !== "project" || !context.projectId) return fail({ status: "needs_context", message: NO_PROJECT_MESSAGE });
    return { ok: true, project: { projectId: context.projectId, name: context.projectName, role: context.projectRole } };
  }

  if (env.projects.status !== "ready") return fail({ status: "needs_context", message: PROJECTS_LOADING_MESSAGE });
  const matches = bestMatches(
    usable,
    (entry) => entry.projectId,
    (entry) => [entry.name, entry.projectKey ?? ""].filter(Boolean),
    normalizeVietnamese(reference),
  );
  if (matches.length === 0) return fail({ status: "not_found", message: NOT_FOUND_MESSAGE });
  if (matches.length > 1) {
    return fail({
      status: "needs_selection",
      message: `Có ${matches.length} dự án trùng tên. Bạn chọn giúp mình:`,
      options: matches.slice(0, MAX_CHOICES).map((entry) => projectOption(entry, intent)),
    });
  }
  const [entry] = matches;
  return { ok: true, project: { projectId: entry.projectId, name: entry.name, role: entry.myRole } };
}

interface ResolvedCourse {
  courseId: string;
  name: string | undefined;
}

type CourseLookup = { ok: true; course: ResolvedCourse } | { ok: false; resolution: Resolution };

function courseOption(entry: CourseDirectoryEntry, intent: NavigationIntent): ChoiceOption {
  const label = entry.section ? `${entry.name} (${entry.courseCode} · ${entry.section})` : `${entry.name} (${entry.courseCode})`;
  return { label, intent: { ...intent, rawParams: { ...intent.rawParams, courseId: entry.courseId } } };
}

function lookupCourse(intent: NavigationIntent, env: ResolverEnv): CourseLookup {
  const { courseId, course: reference } = intent.rawParams;
  const fail = (resolution: Resolution): CourseLookup => ({ ok: false, resolution });
  const { context } = env;
  const fromContext = context.pageType === "teacherCourse" && context.courseId;

  if (courseId) {
    if (fromContext && context.courseId === courseId) return { ok: true, course: { courseId, name: context.courseName } };
    // Khu giảng viên không có bằng chứng phân công lớp ở phía giao diện: chỉ dùng lớp đang mở hoặc lớp có trong danh sách đã tải.
    if (env.courses.status !== "ready") return fail({ status: "needs_context", message: COURSES_LOADING_MESSAGE });
    const found = env.courses.entries.filter(isUsableCourseEntry).find((candidate) => candidate.courseId === courseId);
    if (!found) return fail({ status: "not_found", message: NOT_FOUND_MESSAGE });
    return { ok: true, course: { courseId: found.courseId, name: found.name } };
  }

  const usable = env.courses.entries.filter(isUsableCourseEntry);

  if (!reference || reference === "current") {
    if (!fromContext || !context.courseId) return fail({ status: "needs_context", message: NO_COURSE_MESSAGE });
    return { ok: true, course: { courseId: context.courseId, name: context.courseName } };
  }

  if (env.courses.status !== "ready") return fail({ status: "needs_context", message: COURSES_LOADING_MESSAGE });
  const matches = bestMatches(
    usable,
    (candidate) => candidate.courseId,
    (candidate) => [candidate.name, candidate.courseCode],
    normalizeVietnamese(reference),
  );
  if (matches.length === 0) return fail({ status: "not_found", message: NOT_FOUND_MESSAGE });
  if (matches.length > 1) {
    return fail({
      status: "needs_selection",
      message: `Có ${matches.length} lớp trùng tên. Bạn chọn giúp mình:`,
      options: matches.slice(0, MAX_CHOICES).map((candidate) => courseOption(candidate, intent)),
    });
  }
  const [found] = matches;
  return { ok: true, course: { courseId: found.courseId, name: found.name } };
}

function ready(
  entry: DestinationEntry,
  path: string,
  name: string | undefined,
  pinned: Record<string, string>,
  focusTarget?: FocusTargetId,
): Resolution {
  if (!isSafeInternalPath(path)) return { status: "not_found", message: NOT_FOUND_MESSAGE };
  const subject = entry.scope === "course" ? "lớp" : "dự án";
  // Nhãn đã kết thúc bằng "lớp"/"dự án" ("Tổng quan lớp", "Thông tin dự án") thì không lặp từ.
  const subjectLabel = entry.label.endsWith(subject) ? entry.label : `${entry.label} ${subject}`;
  const result: ReadyResolution = {
    status: "ready",
    destinationId: entry.id,
    label: entry.label,
    displayLabel: name ? `${subjectLabel} ${name}` : entry.label,
    path,
    pinned,
  };
  if (focusTarget) result.focusTarget = focusTarget;
  return result;
}

/**
 * Đổi ý định thô thành một kết quả có kiểm quyền. Mã dự án/lớp chỉ đến từ ngữ cảnh trang hoặc danh sách đã tải, không
 * bao giờ từ chuỗi người dùng; thiếu hoặc không chắc thì không điều hướng (fail closed).
 */
export function resolveDestination(intent: NavigationIntent, env: ResolverEnv): Resolution {
  const entry = getDestination(intent.destinationId);
  const access = entry.access(env);
  if (access === "forbidden") return { status: "forbidden", message: forbiddenMessage(entry.label) };
  if (access === "unavailable") return { status: "unavailable", message: unavailableMessage(entry.label) };

  if (entry.scope === "global") return ready(entry, entry.path(""), undefined, {});

  if (entry.scope === "course") {
    const lookup = lookupCourse(intent, env);
    return lookup.ok
      ? ready(entry, entry.path(lookup.course.courseId), lookup.course.name, { courseId: lookup.course.courseId })
      : lookup.resolution;
  }

  const lookup = lookupProject(intent, env);
  if (!lookup.ok) return lookup.resolution;
  const { projectId, name, role } = lookup.project;

  if (entry.requiresProjectRole === "LEADER" && role !== "LEADER") {
    return { status: "forbidden", message: forbiddenMessage(entry.label) };
  }
  const { focusTarget } = intent;
  if (focusTarget === "project-archive" && role !== "LEADER") {
    return { status: "forbidden", message: forbiddenMessage("Lưu trữ dự án") };
  }
  if (focusTarget === "project-risk" && !env.aiAvailable) {
    return { status: "unavailable", message: unavailableMessage("Rủi ro dự án") };
  }

  let path = entry.path(projectId);
  const { issueKey } = intent.rawParams;
  if (issueKey) {
    if (!ISSUE_KEY_EXACT.test(issueKey)) return { status: "not_found", message: NOT_FOUND_MESSAGE };
    path = `${path}?issue=${encodeURIComponent(issueKey)}`;
  }
  return ready(entry, path, name, { projectId }, focusTarget);
}

/** Ba khóa so sánh ngữ cảnh lúc gửi với lúc kết quả về (kế hoạch mục 5.5, luật 5). */
export function isSameContext(before: AiPageContext | null, after: AiPageContext): boolean {
  return (
    before !== null &&
    before.pageType === after.pageType &&
    before.projectId === after.projectId &&
    before.courseId === after.courseId
  );
}

export function describeStaleContext(target: ReadyResolution, current: AiPageContext): string {
  return `Bạn đã chuyển sang ${current.displayLabel}. Mình không tự mở nữa, bạn bấm nút nếu vẫn muốn đi tới ${target.displayLabel}.`;
}
