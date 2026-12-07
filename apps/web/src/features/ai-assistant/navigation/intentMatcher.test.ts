import { describe, expect, it } from "vitest";

import { DESTINATIONS } from "@/features/ai-assistant/navigation/destinations";
import { matchIntent } from "@/features/ai-assistant/navigation/intentMatcher";

function match(input: string) {
  const result = matchIntent(input);
  if (result.kind !== "match") throw new Error(`Expected a match for "${input}", got ${result.kind}`);
  return result;
}

describe("matchIntent", () => {
  it.each([
    ["mở my work", "myWork"],
    ["Mở bàn làm việc của tôi", "myWork"],
    ["mở danh sách dự án", "projects"],
    ["mở bảng công việc", "projectBoard"],
    ["vào kanban", "projectBoard"],
    ["mở backlog", "projectBacklog"],
    ["mở mã nguồn", "projectCode"],
    ["mở cài đặt dự án", "projectSettings"],
    ["mở môn học", "courses"],
    ["mở thông báo", "notifications"],
    ["mở hồ sơ", "profileSettings"],
    ["mở tích hợp", "integrationSettings"],
    ["mở bảo mật tài khoản", "securitySettings"],
    ["mở khu giảng viên", "teacherHome"],
    ["mở lớp phụ trách", "teacherCourses"],
    ["mở tổng quan lớp", "teacherCourseOverview"],
    ["mở sinh viên của lớp", "teacherCourseStudents"],
    ["mở nhóm trong lớp", "teacherCourseTeams"],
    ["mở theo dõi lớp", "teacherCourseOversight"],
    ["mở cài đặt lớp", "teacherCourseSettings"],
    ["mở quản lý người dùng", "adminUsers"],
    ["mở nhật ký hệ thống", "adminAuditLogs"],
  ])("maps %s to %s as a command", (input, destinationId) => {
    const result = match(input);
    expect(result.intent.destinationId).toBe(destinationId);
    expect(result.mode).toBe("command");
  });

  it("covers every registry destination with at least one keyword", () => {
    for (const entry of DESTINATIONS) {
      const [keyword] = entry.keywords;
      expect(keyword, entry.id).toBeTruthy();
      const result = matchIntent(`mở ${keyword}`);
      expect(result.kind, entry.id).toBe("match");
    }
  });

  it("understands typing without diacritics", () => {
    expect(match("mo bang cong viec").intent.destinationId).toBe("projectBoard");
    expect(match("di toi danh sach du an").intent.destinationId).toBe("projects");
  });

  it("treats a question about location as a question, not a command", () => {
    const result = match("Danh sách dự án ở đâu?");
    expect(result.intent.destinationId).toBe("projects");
    expect(result.mode).toBe("question");
    expect(match("mở bảng công việc ở đâu?").mode).toBe("question");
  });

  it("does not navigate for a question about what something is", () => {
    expect(matchIntent("Backlog là gì?").kind).toBe("none");
    expect(matchIntent("Bảng công việc hoạt động thế nào?").kind).toBe("none");
    expect(matchIntent("Sprint là gì?").kind).toBe("none");
  });

  it("never navigates on negation", () => {
    expect(matchIntent("đừng mở Kanban").kind).toBe("negated");
    expect(matchIntent("không mở bảng công việc").kind).toBe("negated");
    expect(matchIntent("dung mo my work").kind).toBe("negated");
  });

  it("shows a card instead of opening when the request has no opening verb", () => {
    const result = match("đổi mật khẩu");
    expect(result.intent.destinationId).toBe("securitySettings");
    expect(result.mode).toBe("question");
  });

  it("does not mistake words that merely look like the verb for a command", () => {
    expect(matchIntent("mô tả backlog giúp mình")).toMatchObject({ kind: "match", mode: "question" });
    expect(match("backlog").mode).toBe("question");
  });

  it("reads 'this project' as the current project and a named project as a name", () => {
    expect(match("mở bảng công việc dự án này").intent.rawParams).toEqual({ project: "current" });
    expect(match("mở bảng công việc dự án Thư viện giúp mình").intent.rawParams).toEqual({ project: "thu vien" });
    expect(match("mở dự án Thư viện").intent).toEqual({ destinationId: "projectBoard", rawParams: { project: "thu vien" } });
  });

  it("reads a page keyword right after 'dự án' as the project's name, but not when it follows another word", () => {
    expect(match("mở dự án Kanban").intent).toEqual({ destinationId: "projectBoard", rawParams: { project: "kanban" } });
    expect(match("mở kanban dự án này").intent).toEqual({ destinationId: "projectBoard", rawParams: { project: "current" } });
  });

  it("reads a named class", () => {
    expect(match("mở lớp Công nghệ phần mềm").intent).toEqual({
      destinationId: "teacherCourseOverview",
      rawParams: { course: "cong nghe phan mem" },
    });
    expect(match("mở cài đặt lớp này").intent.rawParams).toEqual({ course: "current" });
  });

  it("extracts an issue key and opens it on the board", () => {
    expect(match("mở UT-12").intent).toEqual({ destinationId: "projectBoard", rawParams: { issueKey: "UT-12" } });
    expect(match("mở bảng công việc UT-12").intent.rawParams.issueKey).toBe("UT-12");
    // Deep link công việc luôn mở ở bảng công việc, kể cả khi người dùng nhắc tới backlog.
    expect(match("mở backlog PRJ7-300").intent).toEqual({ destinationId: "projectBoard", rawParams: { issueKey: "PRJ7-300" } });
  });

  it("maps project info focus keywords to a focus target on the info page", () => {
    const result = match("xem thành viên dự án này");
    expect(result.intent).toEqual({ destinationId: "projectInfo", rawParams: { project: "current" }, focusTarget: "project-members" });
    expect(match("mở thông tin dự án").intent.focusTarget).toBeUndefined();
    expect(match("xem rủi ro dự án này").intent.focusTarget).toBe("project-risk");
  });

  it("never copies a URL typed by the user into the intent", () => {
    const result = match("mở bảng công việc https://evil.example/steal");
    expect(JSON.stringify(result.intent)).not.toContain("evil");
    const javascript = matchIntent("mở javascript:alert(1)");
    expect(JSON.stringify(javascript)).not.toContain("alert");
  });

  it("returns none for small talk and for ambiguous or empty input", () => {
    expect(matchIntent("xin chào").kind).toBe("none");
    expect(matchIntent("").kind).toBe("none");
    expect(matchIntent("mở").kind).toBe("none");
  });
});
