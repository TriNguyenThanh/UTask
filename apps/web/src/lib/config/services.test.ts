import { describe, expect, it, vi } from "vitest";

import { isAiAvailable, isRealService, parseRealServices } from "@/lib/config/services";

describe("parseRealServices", () => {
  it("accepts notifications next to auth", () => {
    expect([...parseRealServices("auth,notifications")].sort()).toEqual(["auth", "notifications"]);
  });
  it("returns an empty set for undefined, empty and blank input", () => {
    expect(parseRealServices(undefined).size).toBe(0);
    expect(parseRealServices("").size).toBe(0);
    expect(parseRealServices(" , ,").size).toBe(0);
  });

  it("parses a trimmed comma-separated list and deduplicates", () => {
    expect([...parseRealServices(" auth , classroom,auth")].sort()).toEqual(["auth", "classroom"]);
  });

  it("throws on unknown names so typos do not silently fall back to mocks", () => {
    expect(() => parseRealServices("auth,clasroom")).toThrow(
      "VITE_REAL_SERVICES chứa giá trị không hợp lệ: clasroom",
    );
  });
});

describe("isRealService", () => {
  it("reads the env value at call time", () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth");
    expect(isRealService("auth")).toBe(true);
    expect(isRealService("classroom")).toBe(false);

    vi.stubEnv("VITE_REAL_SERVICES", "");
    expect(isRealService("auth")).toBe(false);
  });
});

describe("parseRealServices combinations", () => {
  it("requires auth for any other real service", () => {
    expect(() => parseRealServices("work")).toThrow("phải bật cả auth");
    expect(() => parseRealServices("classroom,work")).toThrow("phải bật cả auth");
    expect(() => parseRealServices("notifications")).toThrow("phải bật cả auth");
  });

  it("requires work for a real ai", () => {
    expect(() => parseRealServices("auth,ai")).toThrow("ai thật phải đi cùng work thật");
    expect([...parseRealServices("auth,work,ai")].sort()).toEqual(["ai", "auth", "work"]);
  });

  it("accepts integrations next to auth", () => {
    expect([...parseRealServices("auth,integrations")].sort()).toEqual(["auth", "integrations"]);
  });
});

describe("isAiAvailable", () => {
  it("is false only when work is real but ai is mocked", () => {
    vi.stubEnv("VITE_REAL_SERVICES", "auth,work");
    expect(isAiAvailable()).toBe(false);
    vi.stubEnv("VITE_REAL_SERVICES", "auth,work,ai");
    expect(isAiAvailable()).toBe(true);
    vi.stubEnv("VITE_REAL_SERVICES", "");
    expect(isAiAvailable()).toBe(true);
  });
});
