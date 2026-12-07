import type { GroupJoinRequestDto, GroupTopicDto, OpenGroupDto, RecruitmentDetailsDto, UnassignedStudentDto } from "@/lib/api/classroom/groupFormationEndpoints";
import type { MemberDto } from "@/lib/api/classroom/dto";
import { buildGroup, buildMember } from "@/test/classroomHandlers";

export interface GroupFormationFixture {
  classId: string; userId: string; actor: "student" | "leader" | "teacher";
  groups: RecruitmentDetailsDto[]; openGroups: OpenGroupDto[]; students: UnassignedStudentDto[];
  requests: GroupJoinRequestDto[]; topics: Record<string, GroupTopicDto | null>; member: MemberDto;
  classOpen: boolean;
}
export function buildJoinRequest(overrides: Partial<GroupJoinRequestDto> = {}): GroupJoinRequestDto {
  return { id: "request-1", class_section_id: "class-1", group_id: "group-1", group_name: "Nhóm Alpha", enrollment_id: "enrollment-1", user_id: "student-1", requester_profile: { display_name: "Bạn An" }, status: "PENDING", message: "Mình muốn tham gia.", review_note: "", created_at: "2026-12-01T08:00:00Z", ...overrides };
}
export function buildTopic(overrides: Partial<GroupTopicDto> = {}): GroupTopicDto {
  return { id: "topic-1", group_id: "group-1", class_section_id: "class-1", title: "Ứng dụng học tập", summary: "Hỗ trợ học nhóm", objectives: "Quản lý công việc", status: "DRAFT", teacher_feedback: "", reviewed_by_user_id: null, reviewed_at: null, version: 1, ...overrides };
}
export function buildGroupFormationFixture(overrides: Partial<GroupFormationFixture> = {}): GroupFormationFixture {
  return {
    classId: "class-1", userId: "student-1", actor: "student", classOpen: true,
    groups: [{ ...buildGroup(), name: "Nhóm Alpha", is_recruiting: true, recruitment_note: "Cùng làm đồ án", needed_skills: ["React"] }],
    openGroups: [{ id: "group-1", name: "Nhóm Alpha", member_count: 2, max_size: 5, leader_profile: { display_name: "Trưởng nhóm" }, recruitment_note: "Cùng làm đồ án", needed_skills: ["React"], my_request_status: null }],
    students: [{ user_id: "student-1", display_name: "Bạn An", student_id: "SV001", avatar_url: null }], requests: [], topics: { "group-1": null }, member: buildMember(), ...overrides,
  };
}
