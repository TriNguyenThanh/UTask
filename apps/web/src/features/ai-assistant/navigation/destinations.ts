import type { AuthUser } from "@/features/auth/types";
import { canUseTeacherSpace, isStudentAccount } from "@/features/auth/utils";

/** Khu vực trên trang được phép nhận focus sau khi điều hướng (kế hoạch mục 7.2). Danh sách cứng, không suy từ nội dung hội thoại. */
export type FocusTargetId = "project-overview" | "project-members" | "project-archive" | "project-risk";

export type DestinationId =
  | "myWork"
  | "courses"
  | "projects"
  | "projectBacklog"
  | "projectBoard"
  | "projectInfo"
  | "projectCode"
  | "projectSettings"
  | "teacherHome"
  | "teacherCourses"
  | "teacherCourseOverview"
  | "teacherCourseStudents"
  | "teacherCourseTeams"
  | "teacherCourseOversight"
  | "teacherCourseSettings"
  | "notifications"
  | "profileSettings"
  | "integrationSettings"
  | "securitySettings"
  | "adminUsers"
  | "adminAuditLogs";

/** Cờ dịch vụ và tài khoản mà luật truy cập của từng đích cần biết. Không chứa dữ liệu dự án/lớp. */
export interface DestinationAccessEnv {
  user: AuthUser | null | undefined;
  /** `isRealService("work")`: trang thông tin dự án chỉ có ở Work thật. */
  workEnabled: boolean;
  /** `isRealService("integrations")`: trang mã nguồn chỉ có khi tích hợp GitHub thật. */
  integrationsEnabled: boolean;
}

export type DestinationAccess = "allowed" | "forbidden" | "unavailable";

export interface DestinationEntry {
  id: DestinationId;
  /** Tên hiển thị trong câu trả lời, ví dụ "Bảng công việc". */
  label: string;
  /** Đích cần biết dự án nào, lớp nào, hay không cần. */
  scope: "global" | "project" | "course";
  /** Còn đòi vai trò trong dự án đã xác định (Cài đặt dự án chỉ dành cho trưởng nhóm). */
  requiresProjectRole?: "LEADER";
  /** Dựng đường dẫn nội bộ. `id` là mã dự án/lớp đã được resolver xác minh; luôn mã hóa trước khi ghép. */
  path: (id: string) => string;
  /** Luật truy cập thuần, chỉ dựa vào tài khoản và cờ dịch vụ. */
  access: (env: DestinationAccessEnv) => DestinationAccess;
  /** Cụm từ khóa đã chuẩn hóa (không dấu, chữ thường). Luật khớp lấy cụm dài nhất. */
  keywords: readonly string[];
  /** Cụm từ khóa (đã chuẩn hóa) đồng thời chỉ định khu vực trên trang đích; chỉ tới khu vực trong allowlist (mục 7.2). */
  focusKeywords?: Readonly<Record<string, FocusTargetId>>;
}

const encode = encodeURIComponent;
const signedIn = (env: DestinationAccessEnv): DestinationAccess => (env.user ? "allowed" : "forbidden");
const student = (env: DestinationAccessEnv): DestinationAccess => (isStudentAccount(env.user) ? "allowed" : "forbidden");
const teacher = (env: DestinationAccessEnv): DestinationAccess => (canUseTeacherSpace(env.user) ? "allowed" : "forbidden");
const admin = (env: DestinationAccessEnv): DestinationAccess => (env.user?.roles.includes("SYSTEM_ADMIN") ? "allowed" : "forbidden");

/**
 * Registry đích đến, đối chiếu `app/router/router.tsx`. Không có mục cho `/teacher/courses/:courseId/students/import`,
 * `/teacher/courses/:courseId/teams/:teamId` (trang thao tác sâu cần tham số người dùng chưa nói tới) và
 * `/settings/integrations/github/callback` (route callback OAuth).
 */
export const DESTINATIONS: readonly DestinationEntry[] = [
  { id: "myWork", label: "Bàn làm việc", scope: "global", path: () => "/my-work", access: signedIn, keywords: ["my work", "mywork", "ban lam viec", "viec cua toi", "cong viec cua toi"] },
  { id: "courses", label: "Môn học", scope: "global", path: () => "/courses", access: student, keywords: ["mon hoc", "cac mon hoc", "lop hoc cua toi"] },
  { id: "projects", label: "Danh sách dự án", scope: "global", path: () => "/projects", access: signedIn, keywords: ["danh sach du an", "cac du an", "du an cua toi", "projects"] },
  {
    id: "projectBacklog",
    label: "Backlog",
    scope: "project",
    path: (id) => `/projects/${encode(id)}/backlog`,
    access: signedIn,
    keywords: ["backlog"],
  },
  {
    id: "projectBoard",
    label: "Bảng công việc",
    scope: "project",
    path: (id) => `/projects/${encode(id)}/board`,
    access: signedIn,
    keywords: ["bang cong viec", "kanban", "board", "sprint board"],
  },
  {
    id: "projectInfo",
    label: "Thông tin dự án",
    scope: "project",
    path: (id) => `/projects/${encode(id)}/info`,
    // `ProjectInfoRoute` chuyển hướng về bảng công việc khi Work chưa thật (chế độ demo).
    access: (env) => (env.user ? (env.workEnabled ? "allowed" : "unavailable") : "forbidden"),
    keywords: ["thong tin du an"],
    focusKeywords: {
      "tong quan du an": "project-overview",
      "thanh vien": "project-members",
      "rui ro": "project-risk",
      "luu tru du an": "project-archive",
      archive: "project-archive",
    },
  },
  {
    id: "projectCode",
    label: "Mã nguồn dự án",
    scope: "project",
    path: (id) => `/projects/${encode(id)}/code`,
    access: (env) => (env.user ? (env.integrationsEnabled ? "allowed" : "unavailable") : "forbidden"),
    keywords: ["ma nguon", "kho ma", "repo", "repository"],
  },
  {
    id: "projectSettings",
    label: "Cài đặt dự án",
    scope: "project",
    requiresProjectRole: "LEADER",
    path: (id) => `/projects/${encode(id)}/settings`,
    access: signedIn,
    keywords: ["cai dat du an", "thiet lap du an"],
  },
  { id: "teacherHome", label: "Khu giảng viên", scope: "global", path: () => "/teacher", access: teacher, keywords: ["khu giang vien", "trang giang vien"] },
  { id: "teacherCourses", label: "Lớp phụ trách", scope: "global", path: () => "/teacher/courses", access: teacher, keywords: ["lop phu trach", "danh sach lop"] },
  {
    id: "teacherCourseOverview",
    label: "Tổng quan lớp",
    scope: "course",
    path: (id) => `/teacher/courses/${encode(id)}`,
    access: teacher,
    keywords: ["tong quan lop"],
  },
  {
    id: "teacherCourseStudents",
    label: "Sinh viên của lớp",
    scope: "course",
    path: (id) => `/teacher/courses/${encode(id)}/students`,
    access: teacher,
    keywords: ["sinh vien cua lop", "sinh vien trong lop", "danh sach sinh vien"],
  },
  {
    id: "teacherCourseTeams",
    label: "Nhóm của lớp",
    scope: "course",
    path: (id) => `/teacher/courses/${encode(id)}/teams`,
    access: teacher,
    keywords: ["nhom trong lop", "cac nhom cua lop", "danh sach nhom"],
  },
  {
    id: "teacherCourseOversight",
    label: "Theo dõi lớp",
    scope: "course",
    path: (id) => `/teacher/courses/${encode(id)}/oversight`,
    access: teacher,
    keywords: ["theo doi lop", "giam sat lop", "canh bao lop"],
  },
  {
    id: "teacherCourseSettings",
    label: "Cài đặt lớp",
    scope: "course",
    path: (id) => `/teacher/courses/${encode(id)}/settings`,
    access: teacher,
    keywords: ["cai dat lop"],
  },
  { id: "notifications", label: "Thông báo", scope: "global", path: () => "/notifications", access: signedIn, keywords: ["thong bao"] },
  { id: "profileSettings", label: "Hồ sơ cá nhân", scope: "global", path: () => "/settings/profile", access: signedIn, keywords: ["ho so", "thong tin ca nhan", "cai dat tai khoan", "profile"] },
  { id: "integrationSettings", label: "Cài đặt tích hợp", scope: "global", path: () => "/settings/integrations", access: signedIn, keywords: ["tich hop", "ket noi github", "lien ket github"] },
  { id: "securitySettings", label: "Bảo mật tài khoản", scope: "global", path: () => "/settings/security", access: signedIn, keywords: ["bao mat", "doi mat khau", "mat khau"] },
  { id: "adminUsers", label: "Quản lý người dùng", scope: "global", path: () => "/admin/users", access: admin, keywords: ["quan ly nguoi dung", "nguoi dung he thong", "admin users"] },
  { id: "adminAuditLogs", label: "Nhật ký hệ thống", scope: "global", path: () => "/admin/audit-logs", access: admin, keywords: ["nhat ky he thong", "nhat ky", "audit log", "audit"] },
];

const BY_ID = new Map(DESTINATIONS.map((entry) => [entry.id, entry]));

export function getDestination(id: DestinationId): DestinationEntry {
  const entry = BY_ID.get(id);
  if (!entry) throw new Error(`Đích đến không có trong registry: ${id}`);
  return entry;
}
