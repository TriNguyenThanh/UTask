/** Lớp mà giảng viên đã tải về, để trợ lý đổi tên lớp thành mã lớp. */
export interface CourseDirectoryEntry {
  courseId: string;
  name: string;
  courseCode: string;
  section: string | null;
}

export interface CourseDirectorySnapshot {
  status: "loading" | "ready" | "error";
  entries: readonly CourseDirectoryEntry[];
}

const LOADING: CourseDirectorySnapshot = { status: "loading", entries: [] };

let snapshot: CourseDirectorySnapshot = LOADING;

export function getCourseDirectory(): CourseDirectorySnapshot {
  return snapshot;
}

export function publishCourseDirectory(next: CourseDirectorySnapshot): void {
  snapshot = next;
}

export function resetCourseDirectory(): void {
  snapshot = LOADING;
}

/** Danh sách lớp chỉ chứng minh lớp tồn tại trong phạm vi đã tải. Mục thiếu mã hoặc tên bị bỏ qua khi khớp. */
export function isUsableCourseEntry(entry: CourseDirectoryEntry): boolean {
  return entry.courseId.trim() !== "" && entry.name.trim() !== "";
}
