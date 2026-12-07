/** Dự án trợ lý được phép gọi tên. Chỉ chứa định danh và vai trò, không chứa nội dung nghiệp vụ. */
export interface ProjectDirectoryEntry {
  projectId: string;
  name: string;
  projectKey?: string;
  myRole?: "LEADER" | "MEMBER" | null;
}

export interface ProjectDirectorySnapshot {
  status: "loading" | "ready" | "error";
  entries: readonly ProjectDirectoryEntry[];
}

const LOADING: ProjectDirectorySnapshot = { status: "loading", entries: [] };

let snapshot: ProjectDirectorySnapshot = LOADING;

/** Resolver đọc kho này, không gọi hook. Khi chat đóng, kho giữ bản chụp cuối để yêu cầu còn đang chờ vẫn được giải. */
export function getProjectDirectory(): ProjectDirectorySnapshot {
  return snapshot;
}

export function publishProjectDirectory(next: ProjectDirectorySnapshot): void {
  snapshot = next;
}

/** Chỉ gọi khi đổi tài khoản, để danh sách dự án của người trước không còn trong bộ nhớ. */
export function resetProjectDirectory(): void {
  snapshot = LOADING;
}

/** Bỏ mục thiếu mã hoặc tên: không bao giờ sinh đường dẫn từ dữ liệu không đầy đủ. */
export function isUsableProjectEntry(entry: ProjectDirectoryEntry): boolean {
  return entry.projectId.trim() !== "" && entry.name.trim() !== "";
}
