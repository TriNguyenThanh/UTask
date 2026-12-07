import { act, render } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  resetAiPageContext,
  useAiPageContext,
  useRegisterAiPageContext,
  type AiPageContext,
} from "@/features/ai-assistant/context/pageContext";

const auth = vi.hoisted(() => ({ userId: "user-1" as string | null }));
vi.mock("@/features/auth/AuthProvider", () => ({
  useAuth: () => ({ user: auth.userId ? { id: auth.userId } : null }),
}));

const PROJECT: AiPageContext = {
  pageType: "project",
  projectId: "project-1",
  projectName: "Thư viện",
  projectRole: "LEADER",
  displayLabel: "Dự án Thư viện / Bảng công việc",
};
const OTHER_PROJECT: AiPageContext = { ...PROJECT, projectId: "project-2", projectName: "Cửa hàng", displayLabel: "Dự án Cửa hàng" };

let current: AiPageContext | null = null;
let go: (path: string) => void = () => undefined;

function Probe() {
  current = useAiPageContext();
  go = useNavigate();
  return null;
}

function Registrar({ value }: Readonly<{ value: AiPageContext }>) {
  useRegisterAiPageContext(value);
  return null;
}

function Harness({ showFirst = true, showSecond = false }: Readonly<{ showFirst?: boolean; showSecond?: boolean }>) {
  return (
    <MemoryRouter initialEntries={["/projects/project-1/board"]}>
      <Probe />
      <Routes>
        <Route
          path="/projects/*"
          element={
            <>
              {showFirst ? <Registrar value={PROJECT} /> : null}
              {showSecond ? <Registrar value={OTHER_PROJECT} /> : null}
            </>
          }
        />
        <Route path="*" element={null} />
      </Routes>
    </MemoryRouter>
  );
}

describe("AI page context", () => {
  beforeEach(() => {
    auth.userId = "user-1";
    current = null;
    resetAiPageContext();
  });
  afterEach(() => resetAiPageContext());

  it("returns the context a page registered and drops it as soon as that page unmounts", () => {
    render(<Harness />);
    expect(current).toMatchObject({ pageType: "project", projectId: "project-1", projectRole: "LEADER" });

    act(() => go("/my-work"));
    expect(current).toEqual({ pageType: "myWork", displayLabel: "Bàn làm việc" });
  });

  it("falls back to a label derived from the path when no page registered anything", () => {
    render(
      <MemoryRouter initialEntries={["/settings/security"]}>
        <Probe />
      </MemoryRouter>,
    );
    expect(current).toEqual({ pageType: "settings", displayLabel: "Cài đặt" });
  });

  it("keeps the newer page's context when the previous page unmounts after it", () => {
    const view = render(<Harness showFirst showSecond />);
    // Cả hai cùng đăng ký: bản ghi cuối thuộc trang thứ hai.
    expect(current?.projectId).toBe("project-2");

    view.rerender(<Harness showFirst={false} showSecond />);
    expect(current?.projectId).toBe("project-2");
  });

  it("is cleared by resetAiPageContext", () => {
    render(<Harness />);
    expect(current?.pageType).toBe("project");

    act(() => resetAiPageContext());
    expect(current?.pageType).toBe("other");
  });
});
