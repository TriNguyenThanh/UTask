import { statusForGroup } from "@/features/projects/issueMeta";
import type {
  Epic,
  Issue,
  IssueDetail,
  IssueType,
  ProjectState,
  ProjectWorkspace,
  Sprint,
} from "@/features/projects/types";
import type { WorkProjectShell } from "@/lib/api/work/adapters";
import type {
  BoardCardDto,
  BoardColumnDto,
  EpicDto,
  SprintDto,
  StateDto,
  TaskDto,
  TaskGitHubLinkDto,
} from "@/lib/api/work/dto";

/** Work không lưu màu epic (D6): màu suy ra từ `id` nên ổn định giữa các lần tải. */
const EPIC_COLORS = ["#7c3aed", "#2563eb", "#0891b2", "#059669", "#d97706", "#dc2626", "#db2777", "#475569"];

export function epicColor(id: string): string {
  let hash = 0;
  for (let index = 0; index < id.length; index += 1) {
    hash = (hash * 31 + (id.codePointAt(index) ?? 0)) >>> 0;
  }
  return EPIC_COLORS[hash % EPIC_COLORS.length];
}

export function toProjectState(dto: StateDto): ProjectState {
  return {
    id: dto.id,
    name: dto.name,
    color: dto.color,
    sequence: dto.sequence,
    group: dto.group,
    isDefault: dto.is_default,
  };
}

/** Cột Board theo `sequence` tăng dần (D1). */
export function sortStates(states: readonly ProjectState[]): ProjectState[] {
  return [...states].sort((a, b) => a.sequence - b.sequence);
}

export function initialsOf(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  const first = words[0][0];
  const last = words.length > 1 ? words[words.length - 1][0] : "";
  return (first + last).toUpperCase();
}

const TYPES: Record<string, IssueType> = { STORY: "story", BUG: "bug", TASK: "task" };

export interface IssueContext {
  userId: string;
  statesById: ReadonlyMap<string, ProjectState>;
  /** Task chưa có `sprint_id` (D4): ghép từ `tasks?sprint_id=…`. */
  sprintByTask: ReadonlyMap<string, string>;
}

/** `null` cho SUBTASK: Board và Backlog chỉ hiện task gốc; subtask nằm trong chi tiết. */
export function toIssue(dto: TaskDto, context: IssueContext): Issue | null {
  if (dto.type === "SUBTASK") return null;
  const state = context.statesById.get(dto.state_id);
  const group = state?.group ?? "UNSTARTED";
  const assignee = dto.assignees?.[0];
  const assigneeId = assignee?.user_id ?? dto.assignee_ids[0];
  return {
    id: dto.id,
    key: dto.code,
    type: TYPES[dto.type] ?? "task",
    title: dto.title,
    status: statusForGroup(group),
    statusId: dto.state_id,
    stateGroup: group,
    // Web chỉ có ba mức; URGENT gộp vào "high".
    priority: dto.priority === "LOW" ? "low" : dto.priority === "MEDIUM" ? "medium" : "high",
    storyPoints: dto.story_points ?? 0,
    epicId: dto.epic_id,
    sprintId: context.sprintByTask.get(dto.id) ?? null,
    // Web chỉ hiện một người phụ trách: lấy người đầu tiên.
    assignee: assigneeId
      ? {
          userId: assigneeId,
          displayName: assignee?.display_name ?? "",
          initials: initialsOf(assignee?.display_name ?? ""),
        }
      : null,
    hasPullRequest: false,
    isMine: dto.assignee_ids.includes(context.userId),
    dueAt: dto.due_date,
    updatedAt: dto.updated_at,
    rank: dto.sort_order,
    version: dto.version,
    blocked: dto.is_blocked,
    blockedReason: dto.blocked_reason,
    labels: (dto.labels ?? []).filter((label) => label.deleted_at === null).map(({ id, name, color }) => ({ id, name, color })),
  };
}

export function toEpic(dto: EpicDto, issueCount: number): Epic {
  return { id: dto.id, name: dto.name, color: epicColor(dto.id), issueCount };
}

export function toSprint(dto: SprintDto, issues: readonly Issue[]): Sprint {
  const own = issues.filter((issue) => issue.sprintId === dto.id);
  return {
    id: dto.id,
    name: dto.name,
    state: dto.status === "ACTIVE" ? "active" : dto.status === "COMPLETED" ? "completed" : "upcoming",
    startDate: dto.start_date ?? "",
    endDate: dto.end_date ?? "",
    goal: dto.goal,
    totalPoints: own.reduce((sum, issue) => sum + issue.storyPoints, 0),
    completedPoints: own
      .filter((issue) => issue.stateGroup === "COMPLETED")
      .reduce((sum, issue) => sum + issue.storyPoints, 0),
  };
}

/** Thẻ Board → `Issue`. `null` cho SUBTASK dù Board đã xin `include_subtasks=false`. */
export function toBoardIssue(
  card: BoardCardDto,
  column: Pick<BoardColumnDto, "state_id" | "state_group">,
  context: { userId: string; sprintId: string },
): Issue | null {
  if (card.type === "SUBTASK") return null;
  const group = (column.state_group as ProjectState["group"]) ?? "UNSTARTED";
  const assignee = card.assignees[0];
  return {
    id: card.id,
    key: card.code,
    type: TYPES[card.type] ?? "task",
    title: card.title,
    status: statusForGroup(group),
    statusId: column.state_id,
    stateGroup: group,
    priority: card.priority === "LOW" ? "low" : card.priority === "MEDIUM" ? "medium" : "high",
    storyPoints: card.story_points ?? 0,
    epicId: card.epic_id,
    sprintId: context.sprintId,
    assignee: assignee
      ? { userId: assignee.user_id, displayName: assignee.display_name, initials: initialsOf(assignee.display_name) }
      : null,
    hasPullRequest: card.has_pull_request,
    isMine: card.assignees.some((member) => member.user_id === context.userId),
    dueAt: card.due_date,
    updatedAt: "",
    rank: card.sort_order,
    version: card.version,
    blocked: card.is_blocked,
    blockedReason: card.blocked_reason,
    labels: card.labels.map(({ id, name, color }) => ({ id, name, color })),
  };
}

export interface WorkspaceInput {
  shell: WorkProjectShell;
  userId: string;
  states: readonly StateDto[];
  epics: readonly EpicDto[];
  tasks?: readonly TaskDto[];
  sprints: readonly SprintDto[];
  /** `taskId → sprintId`, ghép từ các lời gọi `sprint_id=<id>` (D4). */
  sprintByTask?: ReadonlyMap<string, string>;
  /** Board dựng từ `kanban`: thẻ đã thành `Issue`, thay cho `tasks`. */
  boardIssues?: readonly Issue[];
}

/** Ghép dữ liệu Work thành `ProjectWorkspace` mà Board/Backlog hiện có đang đọc. */
export function buildWorkspace(input: WorkspaceInput): ProjectWorkspace {
  const { shell, userId } = input;
  const states = sortStates(input.states.map(toProjectState));
  const statesById = new Map(states.map((state) => [state.id, state]));
  const issues: Issue[] =
    (input.boardIssues ? [...input.boardIssues] : undefined) ??
    (input.tasks ?? [])
      .map((task) => toIssue(task, { userId, statesById, sprintByTask: input.sprintByTask ?? new Map() }))
      .filter((issue): issue is Issue => issue !== null)
      .sort((a, b) => a.rank - b.rank || a.key.localeCompare(b.key));

  const epics = input.epics
    .filter((epic) => epic.deleted_at === null)
    .map((epic) => toEpic(epic, issues.filter((issue) => issue.epicId === epic.id).length));

  const sprints = input.sprints
    .filter((sprint) => sprint.archived_at === null)
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((sprint) => toSprint(sprint, issues));

  const { project } = shell;
  return {
    projectId: project.id,
    projectKey: project.identifier,
    name: project.name,
    courseCode: shell.courseCode,
    courseName: shell.className,
    instructorName: "",
    teamName: shell.groupName,
    courseId: project.class_id ?? "",
    teamId: project.classroom_group_id,
    viewer:
      shell.myRole === null
        ? { kind: "course-instructor", courseId: project.class_id ?? "" }
        : { kind: "team-member", role: shell.myRole === "LEADER" ? "leader" : "member" },
    ...(shell.myRole === null ? {} : { myRole: shell.myRole === "LEADER" ? ("leader" as const) : ("member" as const) }),
    repository: project.github_repo_name,
    states,
    epics,
    sprints,
    issues,
  };
}

const GIT_LINK_KINDS: Partial<Record<string, IssueDetail["gitLinks"][number]["kind"]>> = {
  BRANCH: "branch",
  COMMIT: "commit",
  PULL_REQUEST: "pr",
};

/** Tiêu đề (hoặc mã tham chiếu) kèm phần đường dẫn sau `owner/repo`, ví dụ `pull/42`. */
function gitLinkLabel(link: TaskGitHubLinkDto): string {
  const title = link.github_title ?? link.github_ref_id;
  if (!link.github_url) {
    return title;
  }
  try {
    const path = new URL(link.github_url).pathname.split("/").filter(Boolean).slice(2).join("/");
    if (!path || title.includes(path)) {
      return title;
    }
    // Không có tiêu đề: tránh lặp mã tham chiếu (`9a4d8c2 · commit/9a4d8c2`).
    return !link.github_title && path.endsWith(link.github_ref_id) ? path : `${title} · ${path}`;
  } catch {
    return title;
  }
}

/**
 * Chi tiết task cho `IssuePanel`. Bình luận và lịch sử do hook cộng tác nối vào; liên kết Git
 * lấy từ `github_links` của trang chi tiết.
 */
export function toIssueDetail(
  dto: TaskDto,
  issue: Issue,
  members: readonly { user_id: string; display_name: string }[],
): IssueDetail {
  return {
    issue,
    // Không render `description_html` (rule 12): repo chưa có thư viện làm sạch HTML.
    description: dto.description_stripped,
    acceptanceCriteria: dto.acceptance_criteria
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean),
    reporterName: members.find((member) => member.user_id === dto.created_by_user_id)?.display_name ?? "",
    comments: [],
    history: [],
    subtasks: (dto.subtasks ?? []).map((subtask) => ({
      id: subtask.id,
      title: subtask.title,
      done: subtask.completed_at !== null,
    })),
    gitLinks: (dto.github_links ?? []).flatMap((link) => {
      const kind = GIT_LINK_KINDS[link.link_type];
      return kind ? [{ kind, label: gitLinkLabel(link), url: link.github_url, status: link.github_status }] : [];
    }),
  };
}
