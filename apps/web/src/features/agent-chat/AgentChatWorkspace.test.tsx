import { StrictMode } from "react";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { server } from "@/mocks/server";
import { renderApp } from "@/test/render";
import { AgentChatWorkspace, useAgentChatContext } from "./AgentChatWorkspace";
import { clearAllChats } from "./sessionStorage";
import type { ChatTurnInput } from "@/lib/api/chat/dto";

const projectId = "11111111-1111-4111-8111-111111111111";
const turnId = "22222222-2222-4222-8222-222222222222";
function conversation(input: ChatTurnInput) {
  const now = new Date().toISOString();
  return {
    turn_id: turnId,
    session_id: input.session_id,
    project_id: input.project_id,
    status: "succeeded",
    created_at: now,
    updated_at: now,
    expires_at: new Date(Date.now() + 60000).toISOString(),
    result: { kind: "answer", message: "Có hai công việc cần hoàn thành." },
    sources: [],
  };
}
function ContextChoice() {
  const chat = useAgentChatContext();
  return (
    <button
      onClick={() =>
        chat?.setTarget({
          type: "task",
          id: "33333333-3333-4333-8333-333333333333",
          label: "UTASK-1",
        })
      }
    >
      Xem UTASK-1
    </button>
  );
}
function setup() {
  return renderApp(
    <StrictMode>
      <AgentChatWorkspace projectId={projectId} projectName="Dự án thử nghiệm">
        <ContextChoice />
      </AgentChatWorkspace>
    </StrictMode>,
  );
}

beforeEach(clearAllChats);
describe("AgentChatWorkspace", () => {
  it("uses the demo launcher and suggestions only fill the composer until Send", async () => {
    const calls: ChatTurnInput[] = [];
    server.use(
      http.post(
        "http://localhost/api/ai/v1/chat/turns",
        async ({ request }) => {
          const input = (await request.json()) as ChatTurnInput;
          expect(request.headers.get("authorization")).toMatch(/^Bearer /);
          expect(request.headers.get("idempotency-key")).toBeTruthy();
          calls.push(input);
          return HttpResponse.json(conversation(input));
        },
      ),
    );
    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(
      screen.getByRole("dialog", { name: "UAssistant" }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Tóm tắt tiến độ" }));
    expect(calls).toHaveLength(0);
    expect(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
    ).toHaveValue("Tóm tắt tiến độ dự án và những công việc đang bị chặn.");
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    expect(
      await screen.findByText("Có hai công việc cần hoàn thành."),
    ).toBeInTheDocument();
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({ project_id: projectId, history: [] });
    expect(
      screen.getByRole("button", { name: "Phiên mới" }).textContent,
    ).toBe("");
    expect(
      screen.getByRole("button", { name: "Ẩn UAssistant" }).textContent,
    ).toBe("");
    await user.click(screen.getByRole("button", { name: "Ẩn UAssistant" }));
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(
      screen.getByText("Có hai công việc cần hoàn thành."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Phiên mới" }));
    expect(
      screen.queryByText("Có hai công việc cần hoàn thành."),
    ).not.toBeInTheDocument();
  });

  it("sends a selected task as initial_target and keeps an empty project scope separate", async () => {
    let payload: ChatTurnInput | undefined;
    server.use(
      http.post(
        "http://localhost/api/ai/v1/chat/turns",
        async ({ request }) => {
          payload = (await request.json()) as ChatTurnInput;
          return HttpResponse.json(conversation(payload));
        },
      ),
    );
    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Xem UTASK-1" }));
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(screen.getByRole("combobox", { name: "Ngữ cảnh" })).toHaveValue(
      "task:33333333-3333-4333-8333-333333333333",
    );
    await user.type(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
      "Tóm tắt công việc",
    );
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    await waitFor(() =>
      expect(payload?.initial_target).toEqual({
        type: "task",
        id: "33333333-3333-4333-8333-333333333333",
      }),
    );
  });

  it("hides with Escape and returns keyboard focus to the launcher", async () => {
    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
    ).toHaveFocus();
    await user.keyboard("{Escape}");
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "Mở UAssistant" })).toHaveFocus();
  });

  it("does not send unknown project identifiers", async () => {
    renderApp(
      <AgentChatWorkspace projectId="project-nexus" projectName="NEXUS">
        <span>Dự án</span>
      </AgentChatWorkspace>,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(screen.getByRole("button", { name: "Gửi" })).toBeDisabled();
    expect(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
    ).toBeDisabled();
  });

  it("applies a returned plan through Work endpoint with Idempotency-Key", async () => {
    const planId = "44444444-4444-4444-8444-444444444444";
    const digest = "e".repeat(64);
    let capturedIdemKey: string | null = null;
    let capturedBody: unknown = null;
    const planPayload = {
      plan_id: planId,
      project_id: projectId,
      version: 1,
      digest,
      actions: [
        {
          action_id: "task_1",
          depends_on: [],
          type: "create_task" as const,
          fields: { title: "Triển khai API" },
        },
      ],
      snapshots: [],
      source_versions: [],
      parent_plan_id: null,
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + 300_000).toISOString(),
    };
    server.use(
      http.post(
        "http://localhost/api/ai/v1/chat/turns",
        async ({ request }) => {
          const input = (await request.json()) as ChatTurnInput;
          return HttpResponse.json({
            ...conversation(input),
            result: {
              kind: "plan",
              message: "Đề xuất tạo 1 công việc.",
              plan: planPayload,
            },
          });
        },
      ),
      http.post(
        `http://localhost/api/work/projects/${projectId}/chat-plans/apply/`,
        async ({ request }) => {
          capturedIdemKey = request.headers.get("Idempotency-Key");
          capturedBody = await request.json();
          return HttpResponse.json({
            success: true,
            message: "Đã áp dụng kế hoạch AI vào dự án.",
            data: {
              plan_id: planId,
              project_id: projectId,
              version: 1,
              digest,
              applied_at: new Date().toISOString(),
              board_revision: 3,
              applied_count: 1,
              results: [
                {
                  action_id: "task_1",
                  type: "create_task",
                  resource_type: "task",
                  resource_id: "66666666-6666-4666-8666-666666666666",
                  version: 1,
                  task_code: "UTASK-12",
                  title: "Triển khai API",
                },
              ],
            },
            meta: null,
            error: null,
            trace_id: "trace-1",
          });
        },
      ),
    );

    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    await user.type(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
      "Tạo task triển khai API",
    );
    await user.click(screen.getByRole("button", { name: "Gửi" }));

    const applyButton = await screen.findByRole("button", { name: "Áp dụng" });
    expect(applyButton).toBeEnabled();
    await user.click(applyButton);

    expect(
      await screen.findByText("Đã áp dụng 1 thao tác vào dự án."),
    ).toBeInTheDocument();
    expect(screen.getByText("UTASK-12 — Triển khai API")).toBeInTheDocument();
    expect(capturedIdemKey).toMatch(/^[0-9a-f-]{36}$/i);
    expect(capturedBody).toEqual({ plan_id: planId, version: 1, digest });
  });

  it("renders answer charts inside the resizable chat panel", async () => {
    server.use(
      http.post(
        "http://localhost/api/ai/v1/chat/turns",
        async ({ request }) => {
          const input = (await request.json()) as ChatTurnInput;
          return HttpResponse.json({
            ...conversation(input),
            result: {
              kind: "answer",
              message: "Thống kê công việc theo trạng thái.",
              visualizations: [
                {
                  type: "chart",
                  chart_kind: "donut",
                  title: "Phân bố trạng thái",
                  unit: "việc",
                  categories: ["Hoàn thành", "Đang làm"],
                  series: [{ name: "Số việc", values: [3, 2], tone: "primary" }],
                },
              ],
            },
          });
        },
      ),
    );
    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    expect(
      screen.queryByRole("button", { name: /Mở rộng khung chat|Thu gọn khung chat/ }),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("dialog")).toHaveClass(
      "w-[min(460px,calc(100vw-24px))]",
    );

    await user.click(screen.getByRole("button", { name: "Biểu đồ thống kê" }));
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    expect(
      await screen.findByRole("img", { name: "Phân bố trạng thái" }),
    ).toBeInTheDocument();
  });

  it("supports dragging edges and keyboard shortcuts to resize and collapse the chat panel", async () => {
    const dispatchPointer = (
      target: Element | Window,
      type: "pointerdown" | "pointermove" | "pointerup",
      clientX: number,
      clientY: number,
    ) => {
      fireEvent(
        target,
        new MouseEvent(type, {
          bubbles: true,
          cancelable: true,
          button: 0,
          clientX,
          clientY,
        }),
      );
    };

    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));

    const dialog = screen.getByRole("dialog");
    const widthHandle = screen.getByRole("separator", {
      name: "Kéo để thay đổi chiều rộng khung chat",
    });
    const heightHandle = screen.getByRole("separator", {
      name: "Kéo để thay đổi chiều cao khung chat",
    });
    const cornerHandle = screen.getByTestId("chat-resize-corner");

    dispatchPointer(widthHandle, "pointerdown", 500, 300);
    dispatchPointer(window, "pointermove", 250, 300);
    dispatchPointer(window, "pointerup", 250, 300);

    expect(dialog.style.width).toBe("710px");
    expect(dialog.style.maxWidth).toBe("calc(100vw - 24px)");
    expect(widthHandle).toHaveAttribute("aria-valuenow", "710");
    expect(localStorage).toHaveLength(0);

    dispatchPointer(heightHandle, "pointerdown", 700, 12);
    dispatchPointer(window, "pointermove", 700, 212);
    dispatchPointer(window, "pointerup", 700, 212);

    const expectedHeight = window.innerHeight - 24 - 200;
    expect(dialog.style.height).toBe(`${expectedHeight}px`);
    expect(heightHandle).toHaveAttribute(
      "aria-valuenow",
      String(expectedHeight),
    );

    fireEvent.doubleClick(widthHandle);
    expect(dialog).toHaveClass("w-[min(460px,calc(100vw-24px))]");

    fireEvent.keyDown(widthHandle, { key: "ArrowLeft" });
    expect(dialog.style.width).toBe("484px");
    fireEvent.keyDown(widthHandle, { key: "ArrowRight", shiftKey: true });
    expect(dialog.style.width).toBe("420px");
    fireEvent.keyDown(widthHandle, { key: "ArrowRight", shiftKey: true });
    expect(dialog.style.width).toBe("360px");

    dispatchPointer(cornerHandle, "pointerdown", 500, 212);
    dispatchPointer(window, "pointermove", 300, 162);
    dispatchPointer(window, "pointerup", 300, 162);
    expect(dialog.style.width).toBe("560px");
    expect(dialog.style.height).toBe(`${expectedHeight + 50}px`);

    fireEvent.doubleClick(cornerHandle);
    expect(dialog).toHaveClass("w-[min(460px,calc(100vw-24px))]");
    expect(dialog).toHaveClass("h-[calc(100dvh-24px)]");
  });
});

it.each([true, false])(
  "shows terminal retry only for explicit metadata %s",
  async (retryable) => {
    const calls: ChatTurnInput[] = [];
    const keys: (string | null)[] = [];
    server.use(
      http.post(
        "http://localhost/api/ai/v1/chat/turns",
        async ({ request }) => {
          const input = (await request.json()) as ChatTurnInput;
          calls.push(input);
          keys.push(request.headers.get("idempotency-key"));
          return HttpResponse.json(
            calls.length > 1
              ? conversation(input)
              : {
                  ...conversation(input),
                  status: "failed",
                  result: null,
                  error: {
                    code: "PROVIDER_UNAVAILABLE",
                    retryable,
                    message: "Chưa phân tích được yêu cầu.",
                  },
                },
          );
        },
      ),
    );
    setup();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
    await user.type(
      screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
      "Phân tích giúp tôi",
    );
    await user.click(screen.getByRole("button", { name: "Gửi" }));
    await screen.findByText("Chưa phân tích được yêu cầu.");
    if (retryable) {
      await user.click(screen.getByRole("button", { name: "Thử lại" }));
      await screen.findByText("Có hai công việc cần hoàn thành.");
      expect(calls).toHaveLength(2);
      expect(calls[1]).toEqual(calls[0]);
      expect(keys[1]).not.toBe(keys[0]);
      expect(screen.getAllByText("Phân tích giúp tôi")).toHaveLength(1);
      expect(
        screen.queryByText("Chưa phân tích được yêu cầu."),
      ).not.toBeInTheDocument();
    } else {
      expect(
        screen.queryByRole("button", { name: "Thử lại" }),
      ).not.toBeInTheDocument();
    }
  },
);

it("announces the retry wait and disables its action until Retry-After passes", async () => {
  let calls = 0;
  server.use(
    http.post("http://localhost/api/ai/v1/chat/turns", async ({ request }) => {
      const input = (await request.json()) as ChatTurnInput;
      calls++;
      return calls === 1
        ? HttpResponse.json(
            {
              error: {
                code: "RATE_LIMITED",
                message: "Hãy chờ một chút.",
                retryable: true,
              },
            },
            { status: 429, headers: { "Retry-After": "1" } },
          )
        : HttpResponse.json(conversation(input));
    }),
  );
  setup();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Mở UAssistant" }));
  await user.type(
    screen.getByRole("textbox", { name: "Tin nhắn cho UAssistant" }),
    "Phân tích",
  );
  await user.click(screen.getByRole("button", { name: "Gửi" }));
  expect(
    await screen.findByRole("button", { name: /Thử lại sau/ }),
  ).toBeDisabled();
  expect(calls).toBe(1);
  await waitFor(
    () => expect(screen.getByRole("button", { name: "Thử lại" })).toBeEnabled(),
    { timeout: 2500 },
  );
  await user.click(screen.getByRole("button", { name: "Thử lại" }));
  await screen.findByText("Có hai công việc cần hoàn thành.");
  expect(calls).toBe(2);
});
