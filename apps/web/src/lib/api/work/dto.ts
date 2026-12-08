/**
 * DTO của Work Service (`/api/work`), nguồn Work OpenAPI 1.4, đối chiếu serializer
 * ngày 19/10/2026. Gồm Project, State, Epic, Label, Sprint và Task (đọc).
 */

export type ProjectMemberRole = "LEADER" | "MEMBER";
export type ProjectMemberStatus = "ACTIVE" | "LEFT" | "REMOVED";
export type ProjectStatusFilter = "active" | "archived" | "all";

export interface ProjectDto {
  id: string;
  identifier: string;
  name: string;
  /** Luôn là chuỗi, có thể rỗng. */
  description: string;
  /** Luôn là chuỗi, có thể rỗng. */
  target_goals: string;
  /** Object tự do, chưa có cấu trúc (B17). */
  tech_stack: Record<string, unknown>;
  start_date: string | null;
  end_date: string | null;
  classroom_group_id: string;
  class_id: string | null;
  group_source_version: number;
  version: number;
  board_revision: number;
  github_repo_name: string | null;
  github_repo_id: string | null;
  github_connection_status: string | null;
  github_synced_at: string | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface ProjectMemberDto {
  id: string;
  user_id: string;
  /** Luôn là chuỗi; có thể rỗng khi `UserProjection` chưa đồng bộ. */
  display_name: string;
  avatar_url: string | null;
  role: ProjectMemberRole;
  status: ProjectMemberStatus;
  weekly_capacity: number;
  github_username: string | null;
  github_user_id: string | null;
  is_github_verified: boolean;
  joined_at: string;
  left_at: string | null;
  updated_at: string;
}

/** `PATCH .../members/{uid}/github/`: tên GitHub do thành viên khai báo và trạng thái xác minh OAuth. */
export interface GitHubMappingDto {
  user_id: string;
  github_username: string | null;
  is_github_verified: boolean;
}

export type StateGroupDto = "BACKLOG" | "UNSTARTED" | "STARTED" | "REVIEW" | "COMPLETED" | "CANCELLED";
export type TaskTypeDto = "TASK" | "BUG" | "STORY" | "SUBTASK";
export type TaskPriorityDto = "LOW" | "MEDIUM" | "HIGH" | "URGENT";
export type SprintStatusDto = "DRAFT" | "ACTIVE" | "COMPLETED";
export type EpicStatusDto = "PLANNED" | "IN_PROGRESS" | "COMPLETED" | "CANCELLED";

export type RelationTypeDto = "BLOCKS" | "BLOCKED_BY" | "DUPLICATE" | "RELATES_TO";

export type GitHubLinkTypeDto = "BRANCH" | "COMMIT" | "PULL_REQUEST";

/** Liên kết task với nhánh, commit hoặc Pull Request (`TaskGitHubLinkSummary`). */
export interface TaskGitHubLinkDto {
  id: string;
  link_type: GitHubLinkTypeDto;
  github_ref_id: string;
  github_title: string | null;
  github_status: string | null;
  github_url: string | null;
}

/** Liên kết task theo góc nhìn của task đang xem (`expand=relations`). */
export interface RelationDto {
  id: string;
  related_task_id: string;
  related_task_code: string;
  relation_type: RelationTypeDto;
}

export type TaskScopeDto = "active" | "archived" | "deleted";

export interface StateDto {
  id: string;
  project_id: string;
  name: string;
  slug: string;
  color: string;
  sequence: number;
  group: StateGroupDto;
  is_default: boolean;
  created_at: string;
}

export interface EpicDto {
  id: string;
  project_id: string;
  name: string;
  description: string;
  lead_user_id: string | null;
  status: EpicStatusDto;
  start_date: string | null;
  target_date: string | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
}

export interface LabelDto {
  id: string;
  project_id: string;
  name: string;
  color: string;
  description: string | null;
  created_at: string;
  deleted_at: string | null;
}

export interface SprintDto {
  id: string;
  project_id: string;
  name: string;
  goal: string;
  status: SprintStatusDto;
  start_date: string | null;
  end_date: string | null;
  sort_order: number;
  version: number;
  started_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface ScopeTotalsDto {
  task_count: number;
  work_item_count: number;
  completed_task_count: number;
  completed_work_item_count: number;
  cancelled_task_count: number;
  cancelled_work_item_count: number;
  blocked_task_count: number;
  overdue_task_count: number;
  estimated_count: number;
  unestimated_count: number;
  known_estimate_points: number;
  completed_estimate_points: number;
  cancelled_estimate_points: number;
  /** `null` khi chưa có công việc để chia. */
  completion_percent: number | null;
}

export interface SprintProgressDto {
  sprint_id: string;
  formula_version: string;
  captured_at: string;
  snapshot_version: number | null;
  totals: ScopeTotalsDto;
}

export interface BurndownDayDto {
  date: string;
  observed_at: string;
  scope_work_item_count: number;
  remaining_work_item_count: number;
  remaining_estimate_points: number;
  unestimated_remaining_count: number;
}

export interface SprintBurndownDto {
  sprint_id: string;
  formula_version: string;
  captured_at: string;
  snapshot_version: number | null;
  days: BurndownDayDto[];
  window_truncated: boolean;
}

export interface SprintScopeResultDto {
  sprint_id: string;
  modified_task_ids: string[];
  is_scope_creep: boolean;
  version: number;
}

export interface SprintCloseResultDto {
  sprint_id: string;
  status: string;
  closed_at: string;
  snapshot_version: number;
  target_sprint_id: string | null;
  summary: Record<string, number>;
}

export interface DashboardDto {
  project_id: string;
  formula_version: string;
  scope: "ACTIVE_TASKS";
  computed_at: string;
  business_date: string;
  source_event_sequence: number;
  board_revision: number;
  totals: ScopeTotalsDto & { dependency_blocked_task_count: number };
  state_distribution: { group: StateGroupDto; task_count: number; work_item_count: number }[];
  assignee_distribution: {
    user_id: string;
    status: string | null;
    weekly_capacity: number | null;
    assigned_work_item_count: number;
    unestimated_work_item_count: number;
    allocated_estimate_points: number;
  }[];
  unassigned_estimate_points: number;
}

export interface TaskAssigneeDto {
  user_id: string;
  /** Có thể rỗng khi `UserProjection` chưa đồng bộ. */
  display_name: string;
  avatar_url: string | null;
}

/** Task theo `TaskSerializer`; các khóa `state/epic/labels/assignees` chỉ có khi truyền `expand`. */
export interface TaskDto {
  id: string;
  project_id: string;
  sequence_id: number;
  /** Ví dụ `NEXUS-12`. */
  code: string;
  epic_id: string | null;
  state_id: string;
  parent_id: string | null;
  type: TaskTypeDto;
  source: string;
  acceptance_criteria: string;
  version: number;
  title: string;
  /** Không render (repo chưa có thư viện làm sạch HTML); dùng `description_stripped`. */
  description_html: string;
  description_stripped: string;
  priority: TaskPriorityDto;
  story_points: number | null;
  due_date: string | null;
  is_blocked: boolean;
  blocked_reason: string | null;
  sort_order: number;
  created_by_user_id: string;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
  deleted_at: string | null;
  assignee_ids: string[];
  label_ids: string[];
  subtasks_count: number;
  comments_count: number;
  attachments_count: number;
  state?: StateDto;
  epic?: EpicDto | null;
  labels?: LabelDto[];
  assignees?: TaskAssigneeDto[];
  /** Chỉ có ở trang chi tiết (`expand=subtasks`). */
  subtasks?: TaskDto[];
  /** Chỉ có ở trang chi tiết (`expand=relations`). */
  relations?: RelationDto[];
  /** Chỉ có ở trang chi tiết (`expand=github_links`). */
  github_links?: TaskGitHubLinkDto[];
}

/** Bình luận trên task hoặc dự án (`CommentSerializer`). `deleted_at` luôn `null` trong danh sách. */
export interface CommentDto {
  id: string;
  project_id: string;
  task_id: string | null;
  user_id: string;
  /** Có thể rỗng khi `UserProjection` chưa đồng bộ. */
  display_name: string;
  avatar_url: string | null;
  content_html: string;
  content_stripped: string;
  /** Server tự gắn khi tác giả là giảng viên đã xác minh. */
  is_teacher_feedback: boolean;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  mentioned_user_ids: string[];
}

/** Dòng lịch sử của task. `old_value`/`new_value` là chuỗi thô (thường là JSON đã tuần tự hóa). */
export interface ActivityDto {
  id: string;
  actor_user_id: string | null;
  verb: string;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
  created_at: string;
}

export type AttachmentStatusDto = "PENDING" | "CONFIRMED" | "EXPIRED";

export interface AttachmentDto {
  id: string;
  project_id: string;
  task_id: string | null;
  file_name: string;
  file_size: number;
  content_type: string;
  status: AttachmentStatusDto;
  expires_at: string | null;
  confirmed_at: string | null;
  deleted_at: string | null;
  uploaded_by_user_id: string;
  created_at: string;
}

/** Phản hồi xin quyền tải lên: `PUT` thẳng `presigned_url` với đúng `headers`, hạn `expires_in` giây. */
export interface AttachmentPresignDto {
  attachment_id: string;
  presigned_url: string;
  headers: Record<string, string>;
  expires_in: number;
}

export interface AttachmentDownloadDto {
  download_url: string;
  expires_in: number;
}

/** Trạng thái task trong `/me/tasks/`. */
export interface MyTaskStateDto {
  id: string;
  name: string;
  color: string;
  group: StateGroupDto;
}

/** Sprint tóm tắt trong `/me/tasks/`. */
export interface MyTaskSprintDto {
  id: string;
  name: string;
  end_date: string | null;
}

/** Dự án trong `/me/tasks/`. */
export interface MyTaskProjectDto {
  id: string;
  identifier: string;
  name: string;
  classroom_class_id: string | null;
  classroom_group_id: string;
}

/** Task cá nhân từ `GET /me/tasks/`. Chỉ task gốc (subtask có `parent_id !== null`). */
export interface MyTaskDto {
  id: string;
  code: string;
  title: string;
  type: TaskTypeDto;
  priority: TaskPriorityDto;
  story_points: number | null;
  due_date: string | null;
  is_blocked: boolean;
  blocked_reason: string | null;
  parent_id: string | null;
  epic_id: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  project: MyTaskProjectDto;
  state: MyTaskStateDto;
  sprint: MyTaskSprintDto | null;
  labels: { id: string; name: string; color: string }[];
}

/** Tiến độ dự án trong `/me/overview/`. */
export interface MyOverviewProjectProgressDto {
  work_item_count: number;
  completed_work_item_count: number;
  completion_percent: number | null;
  overdue_task_count: number;
  blocked_task_count: number;
  known_estimate_points: number;
  completed_estimate_points: number;
}

/** Sprint đang chạy tóm tắt trong `MyOverviewProject`. */
export interface ActiveSprintBriefDto {
  id: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
}

/** Dự án trong `/me/overview/`. */
export interface MyOverviewProjectDto {
  id: string;
  identifier: string;
  name: string;
  classroom_class_id: string | null;
  classroom_group_id: string;
  my_role: ProjectMemberRole;
  last_activity_at: string | null;
  active_sprint: ActiveSprintBriefDto | null;
  progress: MyOverviewProjectProgressDto;
}

/** Bộ đếm task mở trong `/me/overview/`. */
export interface MyOverviewTaskCountsDto {
  total_open: number;
  overdue: number;
  due_today: number;
  due_this_week: number;
  no_due: number;
  blocked: number;
}

/** Phản hồi `GET /me/overview/`. */
export interface MyOverviewDto {
  business_date: string;
  formula_version: string;
  task_counts: MyOverviewTaskCountsDto;
  projects: MyOverviewProjectDto[];
  upcoming_tasks: MyTaskDto[];
}

/** Thẻ trên Board (`GET /projects/{id}/kanban/`): gọn hơn `TaskDto`, có `has_pull_request`. */
export interface BoardCardDto {
  id: string;
  code: string;
  title: string;
  type: TaskTypeDto;
  priority: TaskPriorityDto;
  story_points: number | null;
  due_date: string | null;
  is_blocked: boolean;
  blocked_reason: string | null;
  epic_id: string | null;
  parent_id: string | null;
  sort_order: number;
  version: number;
  assignees: TaskAssigneeDto[];
  labels: Pick<LabelDto, "id" | "name" | "color">[];
  subtasks_count: number;
  comments_count: number;
  attachments_count: number;
  has_pull_request: boolean;
}

export interface BoardColumnDto {
  state_id: string;
  state_name: string;
  state_group: string;
  sequence: number;
  column_total_tasks: number;
  has_more: boolean;
  next_cursor: string | null;
  tasks: BoardCardDto[];
}

export interface BoardDto {
  project_id: string;
  board_revision: number;
  columns: BoardColumnDto[];
  total_columns: number;
  total_tasks: number;
}

export type RepositoryStatusDto = "PENDING" | "CONNECTED" | "DISCONNECTED";

/** Repository GitHub đang gắn với dự án (`Repository`). Mọi trường là `null` khi chưa từng kết nối. */
export interface RepositoryDto {
  project_id: string;
  github_repo_id: string | null;
  github_repo_owner: string | null;
  github_repo_name: string | null;
  github_default_branch: string | null;
  operation_id: string | null;
  status: RepositoryStatusDto | null;
  connection_generation: number | null;
  source_version: number | null;
  synced_at: string | null;
  command_generation: number;
}

export type GitHubActivityStatusDto = "DISCONNECTED" | "PENDING" | "CONNECTED" | "PARTIAL" | "STALE" | "REAUTH_REQUIRED";

export interface GitHubBranchDto {
  name: string;
  sha: string;
  url: string;
  linked_task_ids: string[];
}

export interface GitHubCommitDto {
  id: string;
  title: string;
  url: string;
  occurred_at: string;
  linked_task_ids: string[];
}

export interface GitHubPullRequestDto {
  id: string;
  title: string;
  status: "OPEN" | "MERGED" | "CLOSED";
  url: string;
  occurred_at: string;
  linked_task_ids: string[];
}

export interface GitHubIssueDto {
  id: string;
  title: string;
  status: "OPEN" | "CLOSED";
  url: string;
  occurred_at: string;
}

/** Hoạt động GitHub của dự án (`ProjectGitHubActivity`). Chưa kết nối thì các danh sách rỗng. */
export interface ProjectGitHubActivityDto {
  project_id: string;
  status: GitHubActivityStatusDto;
  repo_id: string | null;
  repo_owner: string | null;
  repo_name: string | null;
  default_branch: string | null;
  connection_generation: number;
  open_pull_requests_count: number;
  branches: GitHubBranchDto[];
  commits: GitHubCommitDto[];
  pull_requests: GitHubPullRequestDto[];
  issues: GitHubIssueDto[];
  synced_at: string | null;
  cached: boolean;
}

export type GitHubLinkConfirmationDto = "PENDING" | "CONFIRMED";

/** Liên kết task với GitHub ở dạng đầy đủ (`GitHubLink`); khác `TaskGitHubLinkDto`, có trạng thái xác nhận. */
export interface GitHubLinkDto {
  id: string;
  task_id: string;
  link_type: GitHubLinkTypeDto;
  github_ref_id: string;
  github_title: string | null;
  github_status: string | null;
  github_url: string | null;
  /** `PENDING`: ứng viên do webhook phát hiện, chưa tính vào tiến độ cho tới khi thành viên xác nhận. */
  confirmation_status: GitHubLinkConfirmationDto;
  confirmed_at: string | null;
  is_verified: boolean;
}
