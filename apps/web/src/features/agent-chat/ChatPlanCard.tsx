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
function displayValue(value: unknown): string {
  if (value == null || value === "") return "Chưa có";
  if (Array.isArray(value))
    return value.length ? value.map(displayValue).join(", ") : "Chưa có";
  if (typeof value === "object") {
    const ref = value as Record<string, unknown>;
    if (typeof ref.action_id === "string")
      return "Theo hành động trong đề xuất";
    return displayValue(
      ref.title ??
        ref.name ??
        ref.task_id ??
        ref.sprint_id ??
        ref.project_id ??
        "Có thông tin liên quan",
    );
  }
  return valueLabels[String(value)] ?? String(value);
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
  applied?: ApplyChatPlanResult;
  onRevise(
    messageId: string,
    plan: PublicChatPlan,
    actions: ChatAction[],
  ): Promise<void>;
  onReload(messageId: string, plan: PublicChatPlan): Promise<void>;
  onApply?(messageId: string, plan: PublicChatPlan): Promise<ApplyChatPlanResult>;
  busy: boolean;
  disabled: boolean;
  now: number;
}

export function ChatPlanCard({
  messageId,
  plan,
  applied,
  onRevise,
  onReload,
  onApply,
  busy,
  disabled,
  now,
}: ChatPlanCardProps) {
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
  const invalid = draft.some(
    (action) => editableField(action)?.value.trim() === "",
  );
  async function submit(kind: "revise" | "reload" | "apply") {
    if (
      locked ||
      isApplied ||
      (kind === "revise" && (expired || invalid || !dirty)) ||
      (kind === "apply" && (expired || dirty || !onApply))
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
        return (
          <div
            key={action.action_id}
            className="grid gap-2 rounded-md border bg-background px-2.5 py-2 text-[0.78rem]"
          >
            <div className="flex items-center justify-between gap-2">
              <strong>
                {index + 1}. {actionLabels[action.type]}
              </strong>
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
            {keys.length ? (
              <div
                className="grid gap-1 rounded bg-muted p-2 text-[0.72rem]"
                aria-label="Xem trước đã kiểm tra"
              >
                {keys.map((key) => (
                  <div key={key} className="grid gap-1 break-words">
                    <strong>{fieldLabels[key]}</strong>
                    <p className="whitespace-pre-wrap text-muted-foreground">
                      Trước: {displayValue(snapshot!.before[key])}
                    </p>
                    <p className="whitespace-pre-wrap">
                      Sau: {displayValue(snapshot!.after[key])}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-muted-foreground">
                {action.type === "start_sprint"
                  ? "Bắt đầu chu kỳ đã chọn."
                  : action.type === "complete_sprint"
                    ? `Công việc dang dở: ${displayValue(action.unfinished_tasks)}.`
                    : "Xem nội dung đề xuất trước khi lưu chỉnh sửa."}
              </p>
            )}
          </div>
        );
      })}
      {dirty ? (
        <p role="status" className="text-muted-foreground">
          Có chỉnh sửa chưa lưu. Phần Trước/Sau vẫn thuộc đề xuất đã kiểm tra;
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
        <Button
          type="button"
          size="sm"
          disabled={locked || expired || dirty || isApplied || !onApply}
          onClick={() => void submit("apply")}
        >
          {pendingKind === "apply"
            ? "Đang áp dụng…"
            : isApplied
              ? "Đã áp dụng"
              : "Áp dụng"}
        </Button>
      </div>
      {busy || pending ? (
        <p role="status">
          {pendingKind === "apply"
            ? "Đang kiểm tra và áp dụng kế hoạch…"
            : "Đang kiểm tra đề xuất…"}
        </p>
      ) : null}
      {dirty && !isApplied ? (
        <p className="text-muted-foreground">
          Lưu sửa hoặc hủy sửa trước khi áp dụng kế hoạch.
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
