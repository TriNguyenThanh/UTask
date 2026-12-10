import { Button } from "@/components/ui/button";
import type {
  ApplyChatPlanResult,
  ChatAction,
  PublicChatPlan,
} from "@/lib/api/chat/dto";
import { ChatMarkdown } from "./ChatMarkdown";
import { ChatPlanCard } from "./ChatPlanCard";
import { ChatVisualizations } from "./ChatVisualizations";
import { sanitizeAgentText, sanitizeVisualizations } from "./displayText";
import {
  EMPTY_CHAT_ENTITY_LABELS,
  type ChatEntityLabels,
  type ChatEntry,
} from "./types";

const prompts = [
  {
    label: "Tóm tắt tiến độ",
    text: "Tóm tắt tiến độ dự án và những công việc đang bị chặn.",
  },
  {
    label: "Biểu đồ thống kê",
    text: "Thống kê tiến độ dự án bằng dashboard và biểu đồ khối lượng công việc theo thành viên.",
  },
  {
    label: "Lập kế hoạch công việc",
    text: "Giúp tôi lập kế hoạch công việc tiếp theo cho dự án.",
  },
  {
    label: "Tạo công việc",
    text: "Giúp tôi đề xuất một công việc mới cho dự án.",
  },
];
const domains: Record<string, string> = {
  project: "Dự án",
  tasks: "Danh sách công việc",
  task: "Công việc",
  sprints: "Các chu kỳ",
  sprint: "Chu kỳ",
  progress: "Tiến độ",
  comments: "Bình luận",
  permissions: "Quyền truy cập",
  member: "Thành viên",
  members: "Thành viên",
  identity: "Tài khoản",
  team: "Thành viên dự án",
  backlog: "Danh sách công việc",
  github: "GitHub",
  work: "Dữ liệu dự án",
};
export interface ChatMessagesProps {
  entries: readonly ChatEntry[];
  entityLabels?: ChatEntityLabels;
  onPrompt(text: string): void;
  onRevise(
    messageId: string,
    plan: PublicChatPlan,
    actions: ChatAction[],
  ): Promise<void>;
  onReload(messageId: string, plan: PublicChatPlan): Promise<void>;
  onApply?(messageId: string, plan: PublicChatPlan): Promise<ApplyChatPlanResult>;
  canApplyLeaderActions?: boolean;
  busyPlanId: string | null;
  disabled: boolean;
  now: number;
  expanded?: boolean;
  onToggleExpand?(): void;
}
export function ChatMessages({
  entries,
  entityLabels = EMPTY_CHAT_ENTITY_LABELS,
  onPrompt,
  onRevise,
  onReload,
  onApply,
  canApplyLeaderActions = true,
  busyPlanId,
  disabled,
  now,
  expanded,
  onToggleExpand,
}: Readonly<ChatMessagesProps>) {
  return (
    <div className="flex flex-col gap-[0.85rem] p-4">
      {!entries.length ? (
        <div className="my-auto rounded-lg border border-dashed bg-background p-5">
          <h3 className="mb-3 text-sm font-semibold">
            Tôi có thể giúp gì cho dự án?
          </h3>
          <div className="flex flex-wrap gap-1.5">
            {prompts.map((prompt) => (
              <Button
                key={prompt.label}
                type="button"
                variant="secondary"
                size="sm"
                className="h-auto whitespace-normal rounded-full border px-2.5 py-1.5 text-left text-xs"
                disabled={disabled}
                onClick={() => onPrompt(prompt.text)}
              >
                {prompt.label}
              </Button>
            ))}
          </div>
        </div>
      ) : (
        entries.map((entry) => (
          <article
            key={entry.id}
            aria-label={entry.role === "user" ? "Bạn" : "Trợ lý"}
            className={`flex max-w-[92%] flex-col gap-1.5 ${entry.role === "user" ? "self-end items-end" : "w-full self-start items-start"}`}
          >
            <div
              className={`w-full rounded-[10px] px-[0.85rem] py-[0.65rem] text-[0.84rem] break-words ${entry.role === "user" ? "rounded-br-[3px] bg-[#5645d4] text-white" : "rounded-bl-[3px] border bg-white text-foreground"}`}
            >
              {entry.role === "assistant" && !entry.error ? (
                <ChatMarkdown text={sanitizeAgentText(entry.text, entityLabels)} />
              ) : (
                <p
                  className={`whitespace-pre-wrap ${entry.error ? "text-destructive" : ""}`}
                  role={entry.error ? "alert" : undefined}
                >
                  {entry.role === "assistant"
                    ? sanitizeAgentText(entry.text, entityLabels)
                    : entry.text}
                </p>
              )}
              {entry.result?.kind === "answer" &&
              entry.result.visualizations?.length ? (
                <ChatVisualizations
                  visualizations={sanitizeVisualizations(
                    entry.result.visualizations,
                    entityLabels,
                  )}
                  expanded={expanded}
                  onToggleExpand={onToggleExpand}
                />
              ) : null}
              {entry.result?.kind === "clarification" ? (
                <div className="mt-2 grid gap-2 border-t pt-2">
                  {entry.result.questions.map((question, index) => (
                    <div key={index}>
                      <p className="text-[0.8rem] font-medium">
                        {sanitizeAgentText(question.question, entityLabels)}
                      </p>
                      <div className="mt-1 flex flex-wrap gap-1.5">
                        {(question.options ?? []).map((option) => {
                          const label = sanitizeAgentText(
                            option.label,
                            entityLabels,
                          );
                          return (
                            <Button
                              key={option.value}
                              type="button"
                              variant="secondary"
                              size="sm"
                              className="h-auto whitespace-normal rounded-full border px-2.5 py-1.5 text-left text-xs"
                              disabled={disabled}
                              onClick={() => onPrompt(`Chọn "${label}".`)}
                            >
                              {label}
                            </Button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}
              {entry.result?.kind === "plan" ? (
                <ChatPlanCard
                  key={`${entry.result.plan.plan_id}:${entry.result.plan.version}:${entry.result.plan.digest}`}
                  messageId={entry.id}
                  plan={entry.result.plan}
                  entityLabels={entityLabels}
                  applied={entry.applied}
                  onRevise={onRevise}
                  onReload={onReload}
                  onApply={onApply}
                  canApplyLeaderActions={canApplyLeaderActions}
                  busy={busyPlanId === entry.result.plan.plan_id}
                  disabled={disabled}
                  now={now}
                />
              ) : null}
              {entry.sources?.length ? (
                <details className="mt-2 text-[0.72rem] text-muted-foreground">
                  <summary className="cursor-pointer">
                    Nguồn ({entry.sources.length})
                  </summary>
                  <ul className="mt-1 grid gap-1">
                    {entry.sources.map((source, index) => (
                      <li key={index} className="rounded bg-muted px-2 py-1">
                        {domains[source.domain] ?? "Dữ liệu liên quan"}
                        {Number.isFinite(Date.parse(source.as_of))
                          ? ` · ${new Date(source.as_of).toLocaleString("vi-VN")}`
                          : ""}
                        {source.warning ? " · Có lưu ý về dữ liệu nguồn" : ""}
                      </li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </div>
          </article>
        ))
      )}
    </div>
  );
}
