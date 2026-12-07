import { afterEach, describe, expect, it, vi } from "vitest";

import { createMockHandlers } from "@/mocks/handlers";
import { createMemoryRepository } from "@/mocks/data/storage";

function handlerPaths() {
  return createMockHandlers("default", createMemoryRepository("default")).map((handler) => String(handler.info.path));
}

afterEach(() => vi.unstubAllEnvs());

describe("createMockHandlers", () => {
  it("serves every demo route when no service is real", () => {
    const paths = handlerPaths();
    expect(paths).toContain("/api/work/api/v1/projects");
    expect(paths).toContain("/api/work/api/v1/courses");
    expect(paths.some((path) => path.startsWith("/api/work/api/v1/notifications"))).toBe(true);
    expect(paths).toContain("/api/work/api/v1/my-work/overview");
    expect(paths).toContain("/api/auth/login");
  });

  it("drops demo project and account routes once work is real, keeping the others", () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,work");
    const paths = handlerPaths();
    expect(paths.filter((path) => path.startsWith("/api/work/api/v1/projects"))).toEqual([]);
    expect(paths.filter((path) => path.startsWith("/api/work/api/v1/me/"))).toEqual([]);
    expect(paths).toContain("/api/work/api/v1/courses");
    expect(paths).toContain("/api/work/api/v1/my-work/overview");
    expect(paths).not.toContain("/api/auth/login");
  });

  it("drops the demo class routes once classroom is real and my-work only when both are", () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom");
    let paths = handlerPaths();
    expect(paths.filter((path) => /\/(teacher\/)?courses/.test(path))).toEqual([]);
    expect(paths.filter((path) => path.startsWith("/api/classroom/"))).toEqual([]);
    expect(paths).toContain("/api/work/api/v1/my-work/overview");

    vi.stubEnv("VITE_REAL_SERVICES", "auth,classroom,work");
    paths = handlerPaths();
    expect(paths.filter((path) => path.startsWith("/api/work/api/v1/my-work"))).toEqual([]);
  });

  it("drops the demo notification routes once notifications is real", () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,notifications");
    expect(handlerPaths().filter((path) => path.startsWith("/api/work/api/v1/notifications"))).toEqual([]);
  });
});
