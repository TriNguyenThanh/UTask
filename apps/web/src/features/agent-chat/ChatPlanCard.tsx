import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api/errors";
import type {
  ApplyChatPlanResult,
  ChatAction,
  PublicChatPlan,
} from "@/lib/api/chat/dto";
import { ChatSessionError, safeServerMessage } from "./chatSession";
import {
  lookupAnyEntityLabel,
  resolveEntityLabel,
  sanitizeAgentText,
  UUID_RE,
} from "./displayText";
import { EMPTY_CHAT_ENTITY_LABELS, type ChatEntityLabels } from "./types";

const actionLabels: Record<ChatAction["type"], string> = {
  create_task: "Tạo công việc",
  update_task: "Sửa công việc",
  create_sprint: "Tạo chu kỳ",
  update_sprint: "Sửa chu kỳ",
  start_sprint: "Bắt đầu chu kỳ",
  complete_sprint: "Hoàn thành chu kỳ",
  add_comment: "Thêm bình luận",
};
const fieldLabels: Record<string, string> = {
  title: "Tiêu đề",
  name: "Tên chu kỳ",
  description_html: "Mô tả",
  acceptance_criteria: "Tiêu chí nghiệm thu",
  priority: "Ưu tiên",
  type: "Loại công việc",
  story_points: "Điểm ước lượng",
  due_date: "Hạn hoàn thành",
  state_id: "Trạng thái",
  assignee_ids: "Người thực hiện",
  sprint: "Chu kỳ",
  parent: "Công việc cha",
  scope_change_reason: "Lý do điều chỉnh",
  goal: "Mục tiêu",
  start_date: "Ngày bắt đầu",
  end_date: "Ngày kết thúc",
  content_html: "Nội dung bình luận",
  status: "Trạng thái",
  unfinished_tasks: "Công việc dang dở",
  target_sprint: "Chu kỳ nhận việc",
  mentioned_user_ids: "Người được nhắc",
};
const valueLabels: Record<string, string> = {
  LOW: "Thấp",
  MEDIUM: "Trung bình",
  HIGH: "Cao",
  URGENT: "Khẩn cấp",
  TASK: "Công việc",
  BUG: "Lỗi",
  STORY: "Yêu cầu",
  SUBTASK: "Công việc con",
  backlog: "Đưa về danh sách công việc",
  move: "Chuyển sang chu kỳ khác",
  DRAFT: "Dự kiến",
  ACTIVE: "Đang diễn ra",
  COMPLETED: "Đã hoàn thành",
  planned: "Dự kiến",
  active: "Đang diễn ra",
  completed: "Đã hoàn thành",
};
const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const LEADER_ONLY_ACTION_TYPES: ReadonlySet<ChatAction["type"]> = new Set([
  "create_task",
  "create_sprint",
  "update_sprint",
  "start_sprint",
  "complete_sprint",
]);

function hasLeaderOnlyAction(actions: readonly ChatAction[]): boolean {
  return actions.some((action) => LEADER_ONLY_ACTION_TYPES.has(action.type));
}

function getApplyButtonLabel(
  pendingKind: "revise" | "reload" | "apply" | null,
  isApplied: boolean,
): string {
  if (pendingKind === "apply") return "Đang áp dụng…";
  if (isApplied) return "Đã áp dụng";
  return "Áp dụng";
}
const RICH_TEXT_KEYS = new Set([
  "description_html",
  "acceptance_criteria",
  "content_html",
  "goal",
]);
const CREATION_BADGE_KEYS = [
  "type",
  "priority",
  "story_points",
  "state_id",
  "due_date",
] as const;
const LONG_TEXT_KEYS = new Set([
  "description_html",
  "acceptance_criteria",
  "scope_change_reason",
  "goal",
  "content_html",
]);

function formatIsoDate(value: string): string {
  const match = ISO_DATE_RE.exec(value.trim());
  return match ? `${match[3]}/${match[2]}/${match[1]}` : value;
}

/** Chỉ gỡ các thẻ định dạng cơ bản an toàn; thẻ lạ giữ nguyên dạng văn bản thuần. */
function formatRichTextPreview(raw: string): string {
  return raw
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<li(?:\s*)>/gi, "\n• ")
    .replace(/<\/(?:p|div|li|h[1-6]|blockquote|pre|ul|ol)>/gi, "\n")
    .replace(
      /<\/?(?:p|div|ul|ol|li|strong|b|em|i|code|pre|h[1-6]|blockquote|span)(?:\s*)>/gi,
      "",
    )
    .replace(/&nbsp;/gi, " ")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/&amp;/gi, "&")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function isEmptyValue(value: unknown, key?: string): boolean {
  if (value == null) return true;
  if (typeof value === "string") {
    return key && RICH_TEXT_KEYS.has(key)
      ? formatRichTextPreview(value) === ""
      : value.trim() === "";
  }
  if (Array.isArray(value)) return value.length === 0;
  return false;
}

function resolveLocalActionLabel(
  actionId: string,
  actions: readonly ChatAction[],
): string {
  const match = actions.find((item) => item.action_id === actionId);
  if (match?.type === "create_task" && match.fields.title.trim()) {
    return `Công việc mới: ${match.fields.title.trim()}`;
  }
  if (match?.type === "create_sprint" && match.fields.name.trim()) {
    return `Chu kỳ mới: ${match.fields.name.trim()}`;
  }
  return "Theo hành động trong đề xuất";
}

function resolveActionTarget(
  action: ChatAction,
  entityLabels: ChatEntityLabels,
  actions: readonly ChatAction[],
): string | null {
  if (action.type === "update_task") {
    return resolveEntityLabel("tasks", action.target.task_id, entityLabels);
  }
  if (
    action.type === "update_sprint" ||
    action.type === "start_sprint" ||
    action.type === "complete_sprint"
  ) {
    return resolveEntityLabel("sprints", action.target.sprint_id, entityLabels);
  }
  if (action.type === "add_comment") {
    if ("action_id" in action.target) {
      return resolveLocalActionLabel(action.target.action_id, actions);
    }
    if ("task_id" in action.target) {
      return resolveEntityLabel("tasks", action.target.task_id, entityLabels);
    }
    if ("project_id" in action.target) {
      return "Toàn dự án";
    }
  }
  return null;
}

function formatFieldValue(
  key: string,
  value: unknown,
  entityLabels: ChatEntityLabels,
  actions: readonly ChatAction[],
): string {
  if (isEmptyValue(value, key)) return "Chưa có";
  if (RICH_TEXT_KEYS.has(key)) {
    return sanitizeAgentText(
      formatRichTextPreview(String(value)),
      entityLabels,
      "Chưa có",
    );
  }
  if (key === "state_id") {
    return resolveEntityLabel("states", String(value), entityLabels);
  }
  if (key === "sprint" || key === "target_sprint") {
    if (typeof value === "object" && value !== null) {
      const ref = value as Record<string, unknown>;
      if (typeof ref.action_id === "string") {
        return resolveLocalActionLabel(ref.action_id, actions);
      }
      if (typeof ref.name === "string" && ref.name.trim()) {
        return sanitizeAgentText(ref.name, entityLabels, "Chu kỳ đã chọn");
      }
      if (typeof ref.sprint_id === "string") {
        return resolveEntityLabel("sprints", ref.sprint_id, entityLabels);
      }
      return "Có thông tin liên quan";
    }
    return resolveEntityLabel("sprints", String(value), entityLabels);
  }
  if (key === "parent") {
    if (typeof value === "object" && value !== null) {
      const ref = value as Record<string, unknown>;
      if (typeof ref.action_id === "string") {
        return resolveLocalActionLabel(ref.action_id, actions);
      }
      if (typeof ref.title === "string" && ref.title.trim()) {
        return sanitizeAgentText(ref.title, entityLabels, "Công việc đã chọn");
      }
      if (typeof ref.task_id === "string") {
        return resolveEntityLabel("tasks", ref.task_id, entityLabels);
      }
      return "Có thông tin liên quan";
    }
    return resolveEntityLabel("tasks", String(value), entityLabels);
  }
  if (key === "assignee_ids" || key === "mentioned_user_ids") {
    return Array.isArray(value)
      ? value
          .map((item) =>
            resolveEntityLabel("members", String(item), entityLabels),
          )
          .join(", ")
      : resolveEntityLabel("members", String(value), entityLabels);
  }
  if (key === "story_points" && typeof value === "number") {
    return `${value} điểm`;
  }
  if (key === "due_date" || key === "start_date" || key === "end_date") {
    return formatIsoDate(String(value));
  }
  if (Array.isArray(value)) {
    return value
      .map((item) => formatFieldValue("", item, entityLabels, actions))
      .join(", ");
  }
  if (typeof value === "object") {
    const ref = value as Record<string, unknown>;
    if (typeof ref.action_id === "string") {
      return resolveLocalActionLabel(ref.action_id, actions);
    }
    const resolved =
      ref.title ??
      ref.name ??
      (typeof ref.task_id === "string"
        ? resolveEntityLabel("tasks", ref.task_id, entityLabels)
        : undefined) ??
      (typeof ref.sprint_id === "string"
        ? resolveEntityLabel("sprints", ref.sprint_id, entityLabels)
        : undefined) ??
      (typeof ref.project_id === "string" ? "Dự án hiện tại" : undefined);
    if (resolved !== undefined) {
      return formatFieldValue("", resolved, entityLabels, actions);
    }
    return "Có thông tin liên quan";
  }
  const str = String(value);
  const mapped = valueLabels[str];
  if (mapped) return mapped;
  const knownEntity = lookupAnyEntityLabel(str, entityLabels);
  if (knownEntity) return knownEntity;
  if (UUID_RE.test(str.trim())) return "Thông tin liên quan";
  return typeof value === "string"
    ? sanitizeAgentText(str, entityLabels, "Chưa có")
    : str;
}

function creationBadgeText(key: string, formatted: string): string {
  if (key === "priority") return `Ưu tiên: ${formatted}`;
  if (key === "state_id") return `Trạng thái: ${formatted}`;
  if (key === "due_date") return `Hạn: ${formatted}`;
  return formatted;
}

function displayValue(
  value: unknown,
  entityLabels: ChatEntityLabels = EMPTY_CHAT_ENTITY_LABELS,
): string {
  if (value == null || value === "") return "Chưa có";
  const str = String(value);
  const mapped = valueLabels[str];
  if (mapped) return mapped;
  const knownEntity = lookupAnyEntityLabel(str, entityLabels);
  if (knownEntity) return knownEntity;
  if (UUID_RE.test(str.trim())) return "Thông tin liên quan";
  return typeof value === "string"
    ? sanitizeAgentText(str, entityLabels, "Chưa có")
    : str;
}
function references(value: unknown, id: string): boolean {
  if (!value || typeof value !== "object") return false;
  if (Array.isArray(value)) return value.some((item) => references(item, id));
  const record = value as Record<string, unknown>;
  return (
    record.action_id === id ||
    Object.values(record).some((item) => references(item, id))
  );
}
function removalReason(
  actions: readonly ChatAction[],
  action: ChatAction,
): string | null {
  if (actions.length <= 1)
    return "Cần giữ ít nhất một hành động trong đề xuất.";
  if (
    actions.some(
      (other) =>
        other.action_id !== action.action_id &&
        (other.depends_on?.includes(action.action_id) ||
          references(other, action.action_id)),
    )
  ) {
    return "Chưa thể bỏ vì hành động khác đang phụ thuộc vào hành động này.";
  }
  return null;
}
function editableField(action: ChatAction): {
  key: "title" | "name" | "content_html";
  value: string;
  label: string;
} | null {
  if (action.type === "add_comment")
    return {
      key: "content_html",
      value: action.content_html,
      label: "Nội dung bình luận",
    };
  if ("fields" in action) {
    if ("title" in action.fields && typeof action.fields.title === "string")
      return { key: "title", value: action.fields.title, label: "Tiêu đề" };
    if ("name" in action.fields && typeof action.fields.name === "string")
      return { key: "name", value: action.fields.name, label: "Tên chu kỳ" };
  }
  return null;
}
export interface ChatPlanCardProps {
  messageId: string;
  plan: PublicChatPlan;
  entityLabels?: ChatEntityLabels;
  applied?: ApplyChatPlanResult;
  onRevise(
    messageId: string,
    plan: PublicChatPlan,
    actions: ChatAction[],
  ): Promise<void>;
  onReload(messageId: string, plan: PublicChatPlan): Promise<void>;
  onApply?(messageId: string, plan: PublicChatPlan): Promise<ApplyChatPlanResult>;
  canApplyLeaderActions?: boolean;
  busy: boolean;
  disabled: boolean;
  now: number;
}

export function ChatPlanCard({
  messageId,
  plan,
  entityLabels = EMPTY_CHAT_ENTITY_LABELS,
  applied,
  onRevise,
  onReload,
  onApply,
  canApplyLeaderActions = true,
  busy,
  disabled,
  now,
}: Readonly<ChatPlanCardProps>) {
  const [draft, setDraft] = useState<ChatAction[]>(() =>
    structuredClone([...plan.actions]),
  );
  const [notice, setNotice] = useState<string | null>(null);
  const [pendingKind, setPendingKind] = useState<"revise" | "reload" | "apply" | null>(null);
  const pending = pendingKind !== null;
  const dirty = JSON.stringify(draft) !== JSON.stringify(plan.actions);
  const expires = Date.parse(plan.expires_at);
  const expired = !Number.isFinite(expires) || expires <= now;
  const isApplied = Boolean(applied);
  const locked = disabled || busy || pending;
  const applyRestrictedToLeader =
    !canApplyLeaderActions && hasLeaderOnlyAction(plan.actions);
  const showApplyButton =
    isApplied || (Boolean(onApply) && !applyRestrictedToLeader);
  const applyButtonLabel = getApplyButtonLabel(pendingKind, isApplied);
  const invalid = draft.some(
    (action) => editableField(action)?.value.trim() === "",
  );
  async function submit(kind: "revise" | "reload" | "apply") {
    if (
      locked ||
      isApplied ||
      (kind === "revise" && (expired || invalid || !dirty)) ||
      (kind === "apply" &&
        (expired || dirty || !onApply || applyRestrictedToLeader))
    ) {
      return;
    }
    setPendingKind(kind);
    setNotice(null);
    try {
      if (kind === "revise") {
        await onRevise(messageId, plan, structuredClone(draft));
      } else if (kind === "reload") {
        await onReload(messageId, plan);
      } else if (onApply) {
        await onApply(messageId, plan);
      }
    } catch (error) {
      const message =
        error instanceof ChatSessionError || error instanceof ApiError
          ? safeServerMessage(error.message)
          : null;
      if (message) {
        setNotice(message);
      } else if (kind === "revise") {
        setNotice("Chưa lưu được chỉnh sửa. Bản nháp vẫn được giữ để bạn kiểm tra.");
      } else if (kind === "reload") {
        setNotice("Chưa tải lại được đề xuất. Bạn có thể thử lại.");
      } else {
        setNotice("Chưa áp dụng được kế hoạch. Bạn có thể thử lại.");
      }
    } finally {
      setPendingKind(null);
    }
  }
  return (
    <section
      aria-label="Đề xuất thay đổi"
      aria-busy={busy || pending}
      className="mt-2.5 grid gap-2.5 rounded-lg border bg-[#fcfcfb] p-3 text-xs text-foreground"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong>Đề xuất · v{plan.version}</strong>
        <span className="text-muted-foreground">
          {expired
            ? "Đã hết hạn"
            : `Hạn ${new Date(expires).toLocaleString("vi-VN")}`}
        </span>
      </div>
      {draft.map((action, index) => {
        const edit = editableField(action);
        const reason = removalReason(draft, action);
        const targetLabel = resolveActionTarget(action, entityLabels, draft);
        const snapshot = plan.snapshots?.find(
          (item) => item.action_id === action.action_id,
        );
        const keys = snapshot
          ? [
              ...new Set([
                ...Object.keys(snapshot.before),
                ...Object.keys(snapshot.after),
              ]),
            ].filter((key) => fieldLabels[key])
          : [];
        const isCreation =
          snapshot != null && Object.keys(snapshot.before).length === 0;
        const creationKeys = isCreation
          ? keys.filter(
              (key) =>
                !isEmptyValue(snapshot.after[key], key) &&
                !(
                  edit &&
                  key === edit.key &&
                  String(snapshot.after[key] ?? "") === edit.value
                ),
            )
          : [];
        const badgeKeys = CREATION_BADGE_KEYS.filter((key) =>
          creationKeys.includes(key),
        );
        const detailKeys = creationKeys.filter(
          (key) =>
            !CREATION_BADGE_KEYS.includes(
              key as (typeof CREATION_BADGE_KEYS)[number],
            ),
        );
        const diffKeys =
          snapshot && !isCreation
            ? keys.filter(
                (key) =>
                  !isEmptyValue(snapshot.before[key], key) ||
                  !isEmptyValue(snapshot.after[key], key),
              )
            : [];
        const hasPreview = isCreation
          ? badgeKeys.length > 0 || detailKeys.length > 0
          : diffKeys.length > 0;
        return (
          <div
            key={action.action_id}
            className="grid gap-2 rounded-md border bg-background px-2.5 py-2 text-[0.78rem]"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <strong>
                  {index + 1}. {actionLabels[action.type]}
                </strong>
                {targetLabel ? (
                  <p className="truncate text-[0.7rem] text-muted-foreground">
                    {targetLabel}
                  </p>
                ) : null}
              </div>
              {draft.length > 1 ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  disabled={locked || expired || isApplied || !!reason}
                  aria-label={`Bỏ hành động ${index + 1}`}
                  aria-describedby={
                    reason ? `${messageId}-remove-${index}` : undefined
                  }
                  onClick={() =>
                    setDraft((items) =>
                      items.filter(
                        (item) => item.action_id !== action.action_id,
                      ),
                    )
                  }
                >
                  Bỏ
                </Button>
              ) : null}
            </div>
            {reason && draft.length > 1 ? (
              <p
                id={`${messageId}-remove-${index}`}
                className="text-[0.7rem] text-muted-foreground"
              >
                {reason}
              </p>
            ) : null}
            {edit ? (
              <label className="grid gap-1">
                <span>{edit.label}</span>
                {edit.key === "content_html" ? (
                  <Textarea
                    value={edit.value}
                    disabled={locked || expired || isApplied}
                    maxLength={100000}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((items) =>
                        items.map((item) =>
                          item.action_id === action.action_id &&
                          item.type === "add_comment"
                            ? { ...item, content_html: value }
                            : item,
                        ),
                      );
                    }}
                  />
                ) : (
                  <Input
                    value={edit.value}
                    disabled={locked || expired || isApplied}
                    maxLength={edit.key === "title" ? 300 : 200}
                    onChange={(event) => {
                      const value = event.target.value;
                      setDraft((items) =>
                        items.map((item) =>
                          item.action_id === action.action_id &&
                          "fields" in item
                            ? ({
                                ...item,
                                fields: { ...item.fields, [edit.key]: value },
                              } as ChatAction)
                            : item,
                        ),
                      );
                    }}
                  />
                )}
              </label>
            ) : null}
            {hasPreview && snapshot ? (
              <div
                className="grid gap-2 rounded bg-muted/70 p-2.5 text-[0.73rem]"
                aria-label="Xem trước đã kiểm tra"
              >
                {isCreation ? (
                  <>
                    {badgeKeys.length ? (
                      <div className="flex flex-wrap gap-1.5">
                        {badgeKeys.map((key) => (
                          <span
                            key={key}
                            className="inline-flex items-center rounded-md border bg-background px-2 py-0.5 text-[0.7rem] font-medium text-foreground"
                          >
                            {creationBadgeText(
                              key,
                              formatFieldValue(
                                key,
                                snapshot.after[key],
                                entityLabels,
                                draft,
                              ),
                            )}
                          </span>
                        ))}
                      </div>
                    ) : null}
                    {detailKeys.length ? (
                      <dl className="grid gap-1.5">
                        {detailKeys.map((key) => {
                          const formatted = formatFieldValue(
                            key,
                            snapshot.after[key],
                            entityLabels,
                            draft,
                          );
                          return LONG_TEXT_KEYS.has(key) ? (
                            <div key={key} className="grid gap-0.5 break-words">
                              <dt className="text-[0.68rem] font-medium text-muted-foreground">
                                {fieldLabels[key]}
                              </dt>
                              <dd className="whitespace-pre-wrap text-foreground">
                                {formatted}
                              </dd>
                            </div>
                          ) : (
                            <div
                              key={key}
                              className="flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5 break-words"
                            >
                              <dt className="text-muted-foreground">
                                {fieldLabels[key]}:
                              </dt>
                              <dd className="font-medium text-foreground">
                                {formatted}
                              </dd>
                            </div>
                          );
                        })}
                      </dl>
                    ) : null}
                  </>
                ) : (
                  diffKeys.map((key) => (
                    <div key={key} className="grid gap-0.5 break-words">
                      <strong>{fieldLabels[key]}</strong>
                      <p className="whitespace-pre-wrap text-muted-foreground">
                        Trước:{" "}
                        {formatFieldValue(
                          key,
                          snapshot.before[key],
                          entityLabels,
                          draft,
                        )}
                      </p>
                      <p className="whitespace-pre-wrap">
                        Sau:{" "}
                        {formatFieldValue(
                          key,
                          snapshot.after[key],
                          entityLabels,
                          draft,
                        )}
                      </p>
                    </div>
                  ))
                )}
              </div>
            ) : action.type === "start_sprint" ? (
              <p className="text-muted-foreground">Bắt đầu chu kỳ đã chọn.</p>
            ) : action.type === "complete_sprint" ? (
              <p className="text-muted-foreground">
                Công việc dang dở: {displayValue(action.unfinished_tasks, entityLabels)}.
              </p>
            ) : !edit ? (
              <p className="text-muted-foreground">
                Xem nội dung đề xuất trước khi lưu chỉnh sửa.
              </p>
            ) : null}
          </div>
        );
      })}
      {dirty ? (
        <p role="status" className="text-muted-foreground">
          Có chỉnh sửa chưa lưu. Phần xem trước vẫn thuộc đề xuất đã kiểm tra;
          bản nháp cần được kiểm tra lại khi lưu.
        </p>
      ) : null}
      {invalid ? (
        <p role="alert" className="text-destructive">
          Vui lòng điền nội dung còn trống trước khi lưu.
        </p>
      ) : null}
      {notice ? (
        <p role="alert" className="text-destructive">
          {notice}
        </p>
      ) : null}
      {expired ? (
        <p className="text-muted-foreground">
          Đề xuất đã hết hạn. Tải lại để kiểm tra trạng thái hiện tại hoặc yêu
          cầu đề xuất mới.
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={locked || isApplied}
          onClick={() => void submit("reload")}
        >
          Tải lại
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={locked || expired || isApplied || !dirty || invalid}
          onClick={() => void submit("revise")}
        >
          Lưu sửa
        </Button>
        {dirty && !isApplied ? (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={locked}
            onClick={() => {
              setDraft(structuredClone([...plan.actions]));
              setNotice(null);
            }}
          >
            Hủy sửa
          </Button>
        ) : null}
        {showApplyButton ? (
          <Button
            type="button"
            size="sm"
            disabled={locked || expired || dirty || isApplied || !onApply}
            onClick={() => void submit("apply")}
          >
            {applyButtonLabel}
          </Button>
        ) : null}
      </div>
      {busy || pending ? (
        <p role="status">
          {pendingKind === "apply"
            ? "Đang kiểm tra và áp dụng kế hoạch…"
            : "Đang kiểm tra đề xuất…"}
        </p>
      ) : null}
      {dirty && !isApplied && showApplyButton ? (
        <p className="text-muted-foreground">
          Lưu sửa hoặc hủy sửa trước khi áp dụng kế hoạch.
        </p>
      ) : null}
      {!showApplyButton ? (
        <p className="text-muted-foreground">
          {applyRestrictedToLeader
            ? "Chỉ trưởng nhóm mới có quyền áp dụng các thao tác quản lý trong kế hoạch này."
            : "Bạn đang ở chế độ chỉ xem nên không thể áp dụng kế hoạch vào dự án."}
        </p>
      ) : null}
      {applied ? (
        <div
          role="status"
          className="rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-2 text-[0.75rem]"
        >
          <p className="font-medium text-emerald-700 dark:text-emerald-300">
            Đã áp dụng {applied.applied_count} thao tác vào dự án.
          </p>
          {applied.results.length ? (
            <ul className="mt-1 grid gap-0.5 text-muted-foreground">
              {applied.results.map((item) => (
                <li key={item.action_id}>
                  {item.task_code ? `${item.task_code} — ` : ""}
                  {item.title ?? actionLabels[item.type]}
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
