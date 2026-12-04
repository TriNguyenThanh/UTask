import { http } from "msw";
import { describe, expect, it } from "vitest";

import { loadCourseDetail, loadCourseEnrollments, loadMyGroup } from "@/lib/api/classroom/loaders";
import { createApiClient } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { server } from "@/mocks/server";
import {
  buildClass,
  buildCourse,
  buildMember,
  buildMyGroupDto,
  buildTeacher,
  classroomHandlers,
  envelopeError,
} from "@/test/classroomHandlers";

const client = createApiClient({ baseUrl: "http://localhost", getAccessToken: () => "token", onUnauthorized: () => undefined });
const ME = "user-1";

function user(id: string, display_name: string) {
  return { id, email: "", student_id: null, display_name, avatar_url: null, bio: null, roles: [], account_status: "ACTIVE" };
}

describe("loadMyGroup", () => {
  it("returns null when enrolled but no group (data: null)", async () => {
    server.use(...classroomHandlers({ classes: [buildClass()], courses: [], myGroup: { "class-1": null } }));
    expect(await loadMyGroup(client, "class-1")).toBeNull();
  });

  it("returns not-enrolled when API responds 403 ENROLLMENT_REQUIRED", async () => {
    server.use(...classroomHandlers({ classes: [buildClass()], courses: [], myGroup: { "class-1": "not-enrolled" } }));
    expect(await loadMyGroup(client, "class-1")).toBe("not-enrolled");
  });

  it("maps the DTO to MyGroup using my_role and members", async () => {
    const dto = buildMyGroupDto({
      id: "g1",
      name: "Nhóm A",
      my_role: "LEADER",
      members: [buildMember({ role: "LEADER" })],
    });
    server.use(...classroomHandlers({ classes: [buildClass()], courses: [], myGroup: { "class-1": dto } }));
    const result = await loadMyGroup(client, "class-1");
    expect(result).not.toBeNull();
    expect(result).not.toBe("not-enrolled");
    if (result && result !== "not-enrolled") {
      expect(result.group.id).toBe("g1");
      expect(result.group.name).toBe("Nhóm A");
      expect(result.myRole).toBe("LEADER");
      expect(result.members).toHaveLength(1);
    }
  });

  it("propagates a non-403 failure without swallowing it", async () => {
    server.use(
      http.get("/api/classroom/classes/:classId/my-group/", () => envelopeError(500, "INTERNAL_ERROR", "Lỗi máy chủ.")),
      ...classroomHandlers({ classes: [buildClass()], courses: [] }),
    );
    await expect(loadMyGroup(client, "class-1")).rejects.toBeInstanceOf(ApiError);
  });
});

describe("loadCourseEnrollments", () => {
  it("maps each student class with its membership and filters out teacher classes", async () => {
    server.use(
      ...classroomHandlers({
        classes: [buildClass({ id: "c1" }), buildClass({ id: "c2", name: "Lớp 2" }), buildClass({ id: "c3", name: "Lớp dạy" })],
        courses: [buildCourse()],
        myGroup: {
          "c1": null,
          "c2": buildMyGroupDto({ id: "g2", name: "Nhóm 2", my_role: "LEADER", class_section: "c2" }),
          "c3": "not-enrolled",
        },
      }),
    );
    const result = await loadCourseEnrollments(client, ME);
    // c3 is filtered out (teacher class)
    expect(result.map((item) => item.courseId)).toEqual(["c1", "c2"]);
    expect(result[0].membership.status).toBe("none");
    expect(result[1].membership).toMatchObject({ status: "assigned", role: "leader" });
  });

  it("returns an empty list for a user with no enrolled classes", async () => {
    server.use(...classroomHandlers({ classes: [], courses: [] }));
    expect(await loadCourseEnrollments(client, ME)).toEqual([]);
  });

  it("issues exactly one request per class (no group probing)", async () => {
    let myGroupRequests = 0;
    server.use(
      http.get("/api/classroom/classes/:classId/my-group/", () => {
        myGroupRequests += 1;
        return new Response(JSON.stringify({ success: true, message: "OK", data: null, meta: null, error: null }), { headers: { "Content-Type": "application/json" } });
      }),
      ...classroomHandlers({
        classes: [buildClass({ id: "c1" }), buildClass({ id: "c2" })],
        courses: [buildCourse()],
      }),
    );
    await loadCourseEnrollments(client, ME);
    expect(myGroupRequests).toBe(2);
  });
});

describe("loadCourseDetail", () => {
  it("fills the instructor name from users/batch", async () => {
    server.use(
      ...classroomHandlers({
        classes: [buildClass()],
        courses: [buildCourse()],
        teachers: { "class-1": [buildTeacher({ user_id: "t1" })] },
        users: [user("t1", "Cô Lan")],
      }),
    );
    expect((await loadCourseDetail(client, ME, "class-1")).instructorName).toBe("Cô Lan");
  });

  it("keeps the page when the instructor lookup fails", async () => {
    server.use(
      http.post("/api/auth/users/batch", () => envelopeError(500, "INTERNAL_ERROR", "Lỗi.")),
      ...classroomHandlers({
        classes: [buildClass()],
        courses: [buildCourse()],
        teachers: { "class-1": [buildTeacher()] },
      }),
    );
    expect((await loadCourseDetail(client, ME, "class-1")).instructorName).toBe("");
  });

  it("rejects with 404 for an unknown class", async () => {
    server.use(...classroomHandlers({ classes: [], courses: [] }));
    await expect(loadCourseDetail(client, ME, "nope")).rejects.toMatchObject({ status: 404 });
  });

  it("rejects with 404 when the user is not enrolled (teacher class)", async () => {
    server.use(
      ...classroomHandlers({
        classes: [buildClass()],
        courses: [buildCourse()],
        myGroup: { "class-1": "not-enrolled" },
      }),
    );
    await expect(loadCourseDetail(client, ME, "class-1")).rejects.toMatchObject({ status: 404 });
  });
});
