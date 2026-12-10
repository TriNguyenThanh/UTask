import "./agentChat.css";

import { Dialog } from "radix-ui";
import { MessageSquare, MessageSquarePlus, Send, Square, X } from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthProvider";
import { myWorkKeys } from "@/features/my-work/queries";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { studentFlowKeys } from "@/lib/query/studentFlowHooks";
import { cn } from "@/lib/utils";
import { workKeys } from "@/lib/query/workHooks";
import { ChatMessages } from "./ChatMessages";
import { CHAT_MAX_MESSAGE_CHARACTERS, ChatSession } from "./chatSession";
import {
  EMPTY_CHAT_ENTITY_LABELS,
  type ChatContextTarget,
  type ChatEntityLabels,
} from "./types";
import {
  MIN_PANEL_HEIGHT,
  MIN_PANEL_WIDTH,
  usePanelResize,
} from "./usePanelResize";

interface ContextValue {
  open: boolean;
  setTargets: (targets: readonly ChatContextTarget[]) => void;
  setTarget: (target: ChatContextTarget | null) => void;
  setEntityLabels: (labels: Partial<ChatEntityLabels>) => void;
}
const ChatContext = createContext<ContextValue | null>(null);
export function useAgentChatContext() {
  return useContext(ChatContext);
}

function mergeRecord(
  current: Readonly<Record<string, string>>,
  incoming?: Readonly<Record<string, string>>,
): Readonly<Record<string, string>> {
  if (!incoming) return current;
  let changed = false;
  for (const [key, value] of Object.entries(incoming)) {
    if (value && current[key] !== value) {
      changed = true;
      break;
    }
  }
  if (!changed) return current;
  const next: Record<string, string> = { ...current };
  for (const [key, value] of Object.entries(incoming)) {
    if (value) next[key] = value;
  }
  return next;
}

function mergeEntityLabels(
  current: ChatEntityLabels,
  patch?: Partial<ChatEntityLabels>,
): ChatEntityLabels {
  if (!patch) return current;
  const states = mergeRecord(current.states, patch.states);
  const sprints = mergeRecord(current.sprints, patch.sprints);
  const tasks = mergeRecord(current.tasks, patch.tasks);
  const members = mergeRecord(current.members, patch.members);
  if (
    states === current.states &&
    sprints === current.sprints &&
    tasks === current.tasks &&
    members === current.members
  ) {
    return current;
  }
  return { states, sprints, tasks, members };
}

/** Auth/Project identity owns the session; navigating child routes never remounts it. */
export function AgentChatWorkspace({
  projectId,
  projectName,
  initialEntityLabels,
  canApplyPlans = true,
  canApplyLeaderActions = true,
  children,
}: Readonly<{
  projectId: string;
  projectName: string;
  initialEntityLabels?: Partial<ChatEntityLabels>;
  canApplyPlans?: boolean;
  canApplyLeaderActions?: boolean;
  children: ReactNode;
}>) {
  const { user } = useAuth();
  if (!user) return <>{children}</>;
  return (
    <ChatWorkspace
      key={user.id + ":" + projectId}
      projectId={projectId}
      projectName={projectName}
      userId={user.id}
      initialEntityLabels={initialEntityLabels}
      canApplyPlans={canApplyPlans}
      canApplyLeaderActions={canApplyLeaderActions}
    >
      {children}
    </ChatWorkspace>
  );
}

function ChatWorkspace({
  projectId,
  projectName,
  userId,
  initialEntityLabels,
  canApplyPlans,
  canApplyLeaderActions,
  children,
}: Readonly<{
  projectId: string;
  projectName: string;
  userId: string;
  initialEntityLabels?: Partial<ChatEntityLabels>;
  canApplyPlans: boolean;
  canApplyLeaderActions: boolean;
  children: ReactNode;
}>) {
  const client = useApiClient();
  const queryClient = useQueryClient();
  const refreshProjectData = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: workKeys.all });
    void queryClient.invalidateQueries({
      queryKey: studentFlowKeys.project(projectId),
    });
    void queryClient.invalidateQueries({ queryKey: studentFlowKeys.projects });
    void queryClient.invalidateQueries({ queryKey: myWorkKeys.overview });
  }, [queryClient, projectId]);
  const session = useMemo(
    () => new ChatSession(client, userId, projectId),
    [userId, projectId],
  );
  session.setClient(client);
  session.setCallbacks({
    onPlanApplied: refreshProjectData,
    onWorkspaceStale: refreshProjectData,
  });
  const state = useSyncExternalStore(
    session.subscribe,
    session.getSnapshot,
    session.getSnapshot,
  );
  useEffect(() => {
    session.start();
    return () => session.dispose();
  }, [session]);
  const [targets, setTargets] = useState<readonly ChatContextTarget[]>([]);
  const [entityLabels, setEntityLabelsState] = useState<ChatEntityLabels>(
    EMPTY_CHAT_ENTITY_LABELS,
  );
  const setEntityLabels = useCallback((labels: Partial<ChatEntityLabels>) => {
    setEntityLabelsState((current) => mergeEntityLabels(current, labels));
  }, []);
  const resolvedEntityLabels = useMemo<ChatEntityLabels>(
    () => ({
      states: { ...initialEntityLabels?.states, ...entityLabels.states },
      sprints: {
        ...initialEntityLabels?.sprints,
        ...entityLabels.sprints,
      },
      tasks: { ...initialEntityLabels?.tasks, ...entityLabels.tasks },
      members: {
        ...initialEntityLabels?.members,
        ...entityLabels.members,
      },
    }),
    [initialEntityLabels, entityLabels],
  );
  const panelRef = useRef<HTMLDivElement>(null);
  const resize = usePanelResize(panelRef);
  const context = useMemo(
    () => ({
      open: state.open,
      setTargets,
      setTarget: session.setTarget,
      setEntityLabels,
    }),
    [state.open, session, setEntityLabels],
  );
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!state.open) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [state.open]);
  const composer = useRef<HTMLTextAreaElement>(null);
  const messages = useRef<HTMLDivElement>(null);
  const followMessages = useRef(true);
  useEffect(() => {
    if (followMessages.current)
      messages.current?.scrollTo?.({
        top: messages.current.scrollHeight,
        behavior: "auto",
      });
  }, [state.entries, state.open, state.turnStatus]);
  const retrySeconds = Math.max(
    0,
    Math.ceil(((state.retryAt ?? 0) - now) / 1000),
  );
  const busy =
    state.sending || state.activeTurnId !== null || state.busyPlanId !== null;
  const projectAvailable = z.uuid().safeParse(projectId).success;
  const options = targets.filter(
    (target) => z.uuid().safeParse(target.id).success,
  );
  if (
    state.target &&
    !options.some(
      (target) =>
        target.id === state.target?.id && target.type === state.target.type,
    )
  )
    options.push(state.target);
  const prefill = (text: string) => {
    session.setDraft(text);
    composer.current?.focus();
  };
  return (
    <ChatContext.Provider value={context}>
      {children}
      <Dialog.Root
        modal={false}
        open={state.open}
        onOpenChange={session.setOpen}
      >
        <Dialog.Trigger asChild>
          <Button
            className="fixed right-6 bottom-6 z-[45] h-auto gap-2.5 rounded-full px-[1.1rem] py-3 text-sm font-semibold shadow-[0_8px_24px_rgba(26,28,28,0.16)] motion-safe:transition-transform active:scale-[.97]"
            aria-label="Mở UAssistant"
          >
            <MessageSquare className="size-[18px]" aria-hidden />
            UAssistant
            {busy ? (
              <span className="rounded-full bg-white/20 px-1.5 py-0.5 text-[11px]">
                Đang trả lời
              </span>
            ) : null}
          </Button>
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Content
            ref={panelRef}
            aria-describedby="agent-chat-description"
            style={resize.panelStyle}
            className={cn(
              "fixed right-3 bottom-3 z-[60] flex flex-col overflow-hidden rounded-xl border bg-background text-foreground shadow-[0_18px_48px_rgba(26,28,28,0.14)] outline-none motion-safe:animate-[agent-chat-enter_280ms_cubic-bezier(.32,.72,0,1)]",
              resize.activeAxis !== null
                ? "transition-none select-none"
                : "motion-safe:transition-[width,height] motion-safe:duration-200",
              resize.widthClass,
              resize.heightClass,
            )}
            onOpenAutoFocus={(event) => {
              event.preventDefault();
              composer.current?.focus();
            }}
            onInteractOutside={(event) => event.preventDefault()}
            onEscapeKeyDown={(event) => {
              event.stopPropagation();
            }}
          >
            <div
              role="separator"
              tabIndex={0}
              aria-orientation="vertical"
              aria-label="Kéo để thay đổi chiều rộng khung chat"
              aria-valuemin={MIN_PANEL_WIDTH}
              aria-valuemax={resize.maxWidth}
              aria-valuenow={resize.effectiveWidth}
              title="Kéo sang trái/phải để đổi chiều rộng; nhấp đúp để đặt lại"
              data-dragging={
                resize.activeAxis === "width" || resize.activeAxis === "both"
              }
              className="group absolute inset-y-4 left-0 z-30 flex w-2 cursor-ew-resize touch-none items-center justify-center focus-visible:outline-none"
              onPointerDown={(event) => resize.startResize("width", event)}
              onDoubleClick={() => resize.resetAxis("width")}
              onKeyDown={resize.onWidthKeyDown}
            >
              <span
                aria-hidden
                className="h-12 w-1 rounded-full bg-border/80 opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:bg-[#5645d4] group-focus-visible:opacity-100 group-data-[dragging=true]:bg-[#5645d4] group-data-[dragging=true]:opacity-100"
              />
            </div>
            <div
              role="separator"
              tabIndex={0}
              aria-orientation="horizontal"
              aria-label="Kéo để thay đổi chiều cao khung chat"
              aria-valuemin={MIN_PANEL_HEIGHT}
              aria-valuemax={resize.maxHeight}
              aria-valuenow={resize.effectiveHeight}
              title="Kéo lên/xuống để đổi chiều cao; nhấp đúp để đặt lại"
              data-dragging={
                resize.activeAxis === "height" || resize.activeAxis === "both"
              }
              className="group absolute inset-x-4 top-0 z-30 flex h-2 cursor-ns-resize touch-none items-center justify-center focus-visible:outline-none"
              onPointerDown={(event) => resize.startResize("height", event)}
              onDoubleClick={() => resize.resetAxis("height")}
              onKeyDown={resize.onHeightKeyDown}
            >
              <span
                aria-hidden
                className="h-1 w-12 rounded-full bg-border/80 opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:bg-[#5645d4] group-focus-visible:opacity-100 group-data-[dragging=true]:bg-[#5645d4] group-data-[dragging=true]:opacity-100"
              />
            </div>
            <div
              aria-hidden
              data-testid="chat-resize-corner"
              title="Kéo góc để thay đổi kích thước khung chat; nhấp đúp để đặt lại"
              className="absolute top-0 left-0 z-30 size-3.5 cursor-nwse-resize touch-none"
              onPointerDown={(event) => resize.startResize("both", event)}
              onDoubleClick={() => resize.resetAxis("both")}
            />
            <header className="flex shrink-0 items-center justify-between gap-2 border-b bg-card px-4 py-[.85rem]">
              <div className="min-w-0">
                <Dialog.Title className="flex items-center gap-2 text-[15px] font-semibold">
                  UAssistant
                  {busy ? (
                    <span
                      role="status"
                      className="rounded-full bg-primary-subtle px-2 py-0.5 text-[10px] font-medium text-primary"
                    >
                      Đang trả lời
                    </span>
                  ) : null}
                </Dialog.Title>
                <Dialog.Description
                  id="agent-chat-description"
                  className="mt-0.5 truncate text-[11.5px] text-muted-foreground"
                >
                  {projectName}
                </Dialog.Description>
              </div>
              <div className="flex shrink-0 items-center gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  className="size-7 text-muted-foreground hover:text-foreground"
                  aria-label="Phiên mới"
                  title="Phiên mới"
                  disabled={busy}
                  onClick={session.newSession}
                >
                  <MessageSquarePlus className="size-4" aria-hidden />
                </Button>
                <Dialog.Close asChild>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    className="size-7 text-muted-foreground hover:text-foreground"
                    aria-label="Ẩn UAssistant"
                    title="Ẩn"
                  >
                    <X className="size-4" aria-hidden />
                  </Button>
                </Dialog.Close>
              </div>
            </header>
            <div className="flex shrink-0 items-center gap-2 border-b bg-card px-4 py-2 text-xs">
              <label
                htmlFor="agent-chat-target"
                className="shrink-0 text-muted-foreground"
              >
                Ngữ cảnh
              </label>
              <select
                id="agent-chat-target"
                value={
                  state.target ? state.target.type + ":" + state.target.id : ""
                }
                disabled={busy}
                className="min-w-0 flex-1 rounded-md border bg-background px-2 py-1 text-xs focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                onChange={(event) =>
                  session.setTarget(
                    options.find(
                      (target) =>
                        target.type + ":" + target.id === event.target.value,
                    ) ?? null,
                  )
                }
              >
                <option value="">Dự án</option>
                {options.map((target) => (
                  <option
                    key={target.type + ":" + target.id}
                    value={target.type + ":" + target.id}
                  >
                    {target.type === "task" ? "Công việc: " : "Chu kỳ: "}
                    {target.label}
                  </option>
                ))}
              </select>
            </div>
            <div
              ref={messages}
              role="log"
              aria-label="Nội dung trò chuyện"
              aria-live="polite"
              aria-relevant="additions"
              className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
              onScroll={(event) => {
                const element = event.currentTarget;
                followMessages.current =
                  element.scrollHeight -
                    element.scrollTop -
                    element.clientHeight <
                  80;
              }}
            >
              <ChatMessages
                entries={state.entries}
                entityLabels={resolvedEntityLabels}
                onPrompt={prefill}
                onRevise={session.revise}
                onReload={session.reload}
                onApply={canApplyPlans ? session.apply : undefined}
                canApplyLeaderActions={canApplyPlans && canApplyLeaderActions}
                busyPlanId={state.busyPlanId}
                disabled={busy}
                now={now}
                expanded={resize.isExpanded}
                onToggleExpand={resize.toggleExpanded}
              />
            </div>
            {state.notice ? (
              <div
                role="alert"
                className="shrink-0 border-t border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-950"
              >
                <p>{state.notice}</p>
                {state.retryable ? (
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-1 h-7 text-xs"
                    disabled={state.sending || retrySeconds > 0}
                    onClick={() => void session.retry()}
                  >
                    {retrySeconds > 0
                      ? `Thử lại sau ${retrySeconds} giây`
                      : "Thử lại"}
                  </Button>
                ) : null}
              </div>
            ) : null}
            {state.activeTurnId || state.sending ? (
              <div className="flex shrink-0 items-center justify-between gap-2 border-t bg-primary-subtle px-4 py-2 text-xs text-primary">
                <span role="status">
                  {state.sending
                    ? "Đang gửi tin nhắn…"
                    : state.cancelling
                      ? "Đang hủy lượt trả lời…"
                      : "Đang trả lời…"}
                </span>
                {state.activeTurnId ? (
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-7 gap-1 text-xs"
                    disabled={state.cancelling}
                    onClick={() => void session.cancel()}
                  >
                    <Square className="size-3" aria-hidden />
                    Hủy lượt
                  </Button>
                ) : null}
              </div>
            ) : null}
            <form
              className="grid shrink-0 gap-2 border-t bg-card px-[.9rem] py-3"
              onSubmit={(event) => {
                event.preventDefault();
                followMessages.current = true;
                void session.send();
              }}
            >
              {!projectAvailable ? (
                <p className="text-xs text-muted-foreground">
                  Chưa thể trò chuyện với dự án này. Hãy mở lại dự án từ danh
                  sách dự án.
                </p>
              ) : null}
              <div className="flex items-end gap-2">
                <label htmlFor="agent-chat-message" className="sr-only">
                  Tin nhắn cho UAssistant
                </label>
                <textarea
                  id="agent-chat-message"
                  ref={composer}
                  value={state.draft}
                  maxLength={CHAT_MAX_MESSAGE_CHARACTERS}
                  rows={2}
                  disabled={!projectAvailable}
                  placeholder="Nhập tin nhắn…"
                  className="max-h-32 min-h-11 min-w-0 flex-1 resize-y rounded-lg border bg-background px-3 py-2 text-[.84rem] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  onChange={(event) => session.setDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (
                      event.key === "Enter" &&
                      !event.shiftKey &&
                      !event.nativeEvent.isComposing
                    ) {
                      event.preventDefault();
                      if (
                        !busy &&
                        state.draft.trim() &&
                        state.retryKind !== "submission"
                      ) {
                        followMessages.current = true;
                        void session.send();
                      }
                    }
                  }}
                />
                <Button
                  type="submit"
                  disabled={
                    !projectAvailable ||
                    busy ||
                    !state.draft.trim() ||
                    state.retryKind === "submission"
                  }
                  className="h-10 gap-1.5 px-3 text-xs"
                >
                  <Send className="size-3.5" aria-hidden />
                  Gửi
                </Button>
              </div>
              {state.historyTrimmed ? (
                <p className="text-[11px] text-amber-800">
                  Một số tin cũ không được gửi kèm để giữ cuộc trò chuyện ngắn
                  gọn.
                </p>
              ) : null}
              {!state.storageAvailable ? (
                <p className="text-[11px] text-muted-foreground">
                  Trình duyệt không lưu được bản tạm. Tải lại trang sẽ mất cuộc
                  trò chuyện.
                </p>
              ) : null}
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </ChatContext.Provider>
  );
}
