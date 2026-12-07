import { rankBetween } from "@/features/projects/lib/rank";
import type { TeamRole } from "@/features/my-work/types";
import type { Issue, IssueStatus } from "@/features/projects/types";

/** What to ask the server for after a card was dropped or a menu item chosen. */
export interface MoveIntent {
  status?: IssueStatus;
  /** State id from WorkService; set when status changes via a state-aware column drop. */
  statusId?: string;
  /** `null` = Product Backlog. */
  sprintId?: string | null;
  rank?: number;
  /** The move changes the scope of an active sprint, so the leader must say why. */
  needsReason: boolean;
}

export interface MoveRequest {
  issue: Issue;
  /** Team role of the viewer; `null` for an instructor, who never moves anything. */
  role: TeamRole | null;
  /** Board: the column dropped on (legacy IssueStatus). */
  toStatus?: IssueStatus;
  /** Board: the state id of the column dropped on. */
  toStateId?: string;
  /** Backlog: the section dropped on; `null` is the Product Backlog. */
  toSprintId?: string | null;
  /** Cards visible in the destination list, in order. May contain the moved card. */
  destination: readonly Issue[];
  /**
   * Where in the list: next to this card, or `null` for the end of the list.
   * Left out (`undefined`), the position is not part of the move and the rank
   * is never touched: a status change from a menu keeps the card's priority.
   */
  target?: { key: string; edge: "top" | "bottom" } | null;
  /** Ids of sprints in the `active` state. */
  activeSprintIds: ReadonlySet<string>;
}

function isStateChanged(request: MoveRequest): boolean {
  if (request.toStateId !== undefined) {
    return request.toStateId !== request.issue.statusId;
  }
  return request.toStatus !== undefined && request.toStatus !== request.issue.status;
}

function planMemberMove(
  request: MoveRequest,
  stateChanged: boolean,
  targetStatus: IssueStatus,
): MoveIntent | null {
  if (!request.issue.isMine || !stateChanged) return null;
  return {
    status: targetStatus,
    ...(request.toStateId !== undefined ? { statusId: request.toStateId } : {}),
    needsReason: false,
  };
}

function touchesActiveSprint(
  currentSprintId: string | null,
  nextSprintId: string | null,
  activeSprintIds: ReadonlySet<string>,
): boolean {
  const leavingActive = currentSprintId !== null && activeSprintIds.has(currentSprintId);
  const enteringActive = nextSprintId !== null && activeSprintIds.has(nextSprintId);
  return leavingActive || enteringActive;
}

function computeDropRank(request: MoveRequest): { shouldSet: boolean; rank: number | null } {
  const { issue, destination, target } = request;
  const others = destination.filter((candidate) => candidate.key !== issue.key);
  let insertAt = others.length;
  if (target) {
    const targetIndex = others.findIndex((candidate) => candidate.key === target.key);
    if (targetIndex >= 0) {
      insertAt = target.edge === "top" ? targetIndex : targetIndex + 1;
    }
  }
  const before = insertAt > 0 ? others[insertAt - 1].rank : null;
  const after = insertAt < others.length ? others[insertAt].rank : null;

  // Already between the neighbours it would land between: no new rank needed.
  const alreadyThere =
    (before === null || before < issue.rank) && (after === null || issue.rank < after);
  if (alreadyThere) {
    return { shouldSet: false, rank: null };
  }
  return { shouldSet: true, rank: rankBetween(before, after) };
}

/**
 * Turns a drop into the change to send. Pure, so the permission rules live in
 * one place that tests can reach: the board only mirrors them, the server is
 * the one that decides.
 *
 * - Leader: may change status, sprint and position.
 * - Member: may only change the status of their own task, and keeps its rank.
 * - Anyone else (instructor): nothing.
 *
 * Returns `null` when the drop changes nothing.
 */
export function planMove(request: MoveRequest): MoveIntent | null {
  const { issue, role } = request;
  if (role === null) return null;

  // Hai state có thể cùng nhóm (Backlog và To Do đều là "todo"): khi biết state đích thì so theo id.
  const stateChanged = isStateChanged(request);
  const targetStatus = request.toStatus ?? issue.status;

  if (role === "member") {
    return planMemberMove(request, stateChanged, targetStatus);
  }

  const intent: MoveIntent = { needsReason: false };
  if (stateChanged) {
    intent.status = targetStatus;
    if (request.toStateId !== undefined) intent.statusId = request.toStateId;
  }
  if (request.toSprintId !== undefined && request.toSprintId !== issue.sprintId) {
    intent.sprintId = request.toSprintId;
    intent.needsReason = touchesActiveSprint(issue.sprintId, request.toSprintId, request.activeSprintIds);
  }

  const hasScopeOrStatusChange = intent.status !== undefined || intent.sprintId !== undefined;
  if (request.target === undefined) {
    return hasScopeOrStatusChange ? intent : null;
  }
  // Dropped on itself: the drop target is the card being dragged, nothing moves.
  if (!hasScopeOrStatusChange && request.target?.key === issue.key) {
    return null;
  }

  const dropRank = computeDropRank(request);
  if (dropRank.shouldSet) {
    if (dropRank.rank === null) return null;
    intent.rank = dropRank.rank;
  }

  return hasScopeOrStatusChange || intent.rank !== undefined ? intent : null;
}

/** Position of the move inside a list, for the "lên đầu / xuống cuối" menu items. */
export function planReorderToEdge(
  request: Omit<MoveRequest, "target" | "toStatus" | "toSprintId"> & { edge: "first" | "last" },
): MoveIntent | null {
  const others = request.destination.filter((candidate) => candidate.key !== request.issue.key);
  const target =
    request.edge === "first"
      ? others[0] && { key: others[0].key, edge: "top" as const }
      : null;
  return planMove({
    ...request,
    toStatus: request.issue.status,
    toSprintId: request.issue.sprintId,
    target,
  });
}
