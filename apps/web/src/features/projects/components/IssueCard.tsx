import { AlertTriangle, Ban } from "lucide-react";
import type { ReactNode } from "react";

import { PressableText } from "@/features/projects/components/PressableText";
import type { Issue } from "@/features/projects/types";
import {
  isOverdue,
  PRIORITY_LABELS,
  PRIORITY_STYLES,
  TYPE_LABELS,
} from "@/features/projects/issueMeta";
import { cn } from "@/lib/utils";

/** Số nhãn hiện trên thẻ; phần dư gộp thành "+n". */
const MAX_CARD_LABELS = 3;

const ISSUE_TYPE_STYLES: Record<Issue["type"], string> = {
  bug: "border-rose-200 bg-rose-50 text-rose-700",
  story: "border-emerald-200 bg-emerald-50 text-emerald-700",
  task: "border-blue-200 bg-blue-50 text-blue-700",
};

function IssueCardLabels({ labels }: Readonly<{ labels: Issue["labels"] }>) {
  if (!labels || labels.length === 0) return null;
  return (
    <ul className="mb-2 flex flex-wrap gap-1" aria-label="Nhãn">
      {labels.slice(0, MAX_CARD_LABELS).map((label) => (
        <li
          key={label.id}
          className="inline-flex max-w-full items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium"
          style={{ borderColor: label.color }}
        >
          <span aria-hidden className="size-1.5 shrink-0 rounded-full" style={{ backgroundColor: label.color }} />
          <span className="truncate">{label.name}</span>
        </li>
      ))}
      {labels.length > MAX_CARD_LABELS ? (
        <li className="text-[10px] text-muted-foreground">+{labels.length - MAX_CARD_LABELS}</li>
      ) : null}
    </ul>
  );
}

function IssueCardStatusBadges({ issue, overdue }: Readonly<{ issue: Issue; overdue: boolean }>) {
  if (!issue.blocked && !overdue) return null;
  return (
    <div className="mb-2 flex flex-wrap gap-1.5">
      {issue.blocked ? (
        <span
          className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-1.5 py-0.5 text-[10px] font-semibold text-rose-700"
          title={issue.blockedReason ?? "Đang bị chặn"}
        >
          <Ban className="size-3" aria-hidden />
          Bị chặn
        </span>
      ) : null}
      {overdue ? (
        <span className="inline-flex items-center gap-1 rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
          <AlertTriangle className="size-3" aria-hidden />
          Quá hạn
        </span>
      ) : null}
    </div>
  );
}

function IssueCardAssignee({ assignee }: Readonly<{ assignee: Issue["assignee"] }>) {
  if (assignee) {
    return (
      <span
        className="flex size-5 items-center justify-center rounded-full bg-primary/10 text-[10px] font-bold text-primary"
        title={assignee.displayName}
      >
        {assignee.initials}
      </span>
    );
  }
  return (
    <span
      className="flex size-5 items-center justify-center rounded-full border border-dashed border-outline-subtle text-[9px] text-muted-foreground"
      title="Chưa gán"
    >
      ?
    </span>
  );
}

/**
 * One card on the Kanban board. The card itself is an <article>: the open
 * button, the drag handle and the actions menu are separate controls so each
 * keeps its own accessible name and keyboard behaviour.
 */
export function IssueCard({
  issue,
  onOpen,
  actions,
  highlighted = false,
  closestEdge = null,
}: Readonly<{
  issue: Issue;
  onOpen: (key: string) => void;
  /** Per-card actions menu (the non-drag alternative to moving a card). */
  actions?: ReactNode;
  /** Briefly true right after a move, so the card flashes where it landed. */
  highlighted?: boolean;
  /** Drop indicator edge while another card is dragged over this one. */
  closestEdge?: "top" | "bottom" | null;
}>) {
  const done = issue.status === "done";
  const overdue = isOverdue(issue);
  return (
    <article
      data-issue-key={issue.key}
      className={cn(
        "relative rounded-md border border-outline-subtle bg-card p-3 transition-all hover:border-primary/40 hover:shadow-sm focus-within:border-primary",
        done && "opacity-90",
        issue.blocked && "border-rose-300",
        highlighted && "bg-primary/10",
      )}
    >
      {closestEdge ? (
        <span
          aria-hidden
          className={cn(
            "pointer-events-none absolute inset-x-0 z-10 h-0.5 bg-primary",
            closestEdge === "top" ? "-top-1.5" : "-bottom-1.5",
          )}
        />
      ) : null}
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span
            className={cn(
              "shrink-0 rounded border px-1 py-0.5 text-[10px] font-semibold",
              ISSUE_TYPE_STYLES[issue.type],
            )}
          >
            {TYPE_LABELS[issue.type]}
          </span>
          <span
            className={cn(
              "font-mono text-xs font-semibold",
              done ? "text-muted-foreground line-through" : "text-foreground",
            )}
          >
            {issue.key}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {issue.hasPullRequest ? (
            <span
              className="inline-flex items-center gap-1 rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700"
              title="Có Pull Request"
            >
              <span className="size-1.5 rounded-full bg-emerald-600" aria-hidden />
              <span>PR</span>
            </span>
          ) : null}
          {actions}
        </div>
      </div>

      <PressableText
        onActivate={() => onOpen(issue.key)}
        label={`Mở chi tiết issue ${issue.key}: ${issue.title}`}
        className="mb-3 block w-full rounded text-left text-xs font-medium leading-relaxed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
      >
        <span className={cn(done && "text-muted-foreground")}>{issue.title}</span>
      </PressableText>

      <IssueCardLabels labels={issue.labels} />
      <IssueCardStatusBadges issue={issue} overdue={overdue} />

      <div className="flex items-center justify-between gap-2 border-t border-muted pt-1">
        <span
          className={cn(
            "rounded border px-1.5 py-0.5 text-[10px] font-medium",
            PRIORITY_STYLES[issue.priority],
          )}
        >
          {PRIORITY_LABELS[issue.priority]}
        </span>
        <div className="flex items-center gap-2">
          <span
            className="flex size-5 items-center justify-center rounded-full bg-muted font-mono text-[10px] font-semibold text-muted-foreground"
            title="Story Points"
          >
            {issue.storyPoints}
          </span>
          <IssueCardAssignee assignee={issue.assignee} />
        </div>
      </div>
    </article>
  );
}
