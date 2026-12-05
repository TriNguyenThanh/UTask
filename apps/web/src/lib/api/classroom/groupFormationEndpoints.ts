import type { ApiClient } from "@/lib/api/client";
import type { GroupDto, MemberDto, ProfileDto } from "@/lib/api/classroom/dto";
import type { TopicStatus } from "@/features/courses/types";
import { collectAllPages, MAX_PAGE_SIZE, type ListMeta } from "@/lib/api/pagination";

const ROOT = "/api/classroom";
const groupPath = (id: string) => `${ROOT}/groups/${encodeURIComponent(id)}`;
export type JoinRequestStatus = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";
export interface OpenGroupDto {
  id: string; name: string; member_count: number; max_size: number;
  leader_profile: ProfileDto | null; recruitment_note: string; needed_skills: string[];
  my_request_status: JoinRequestStatus | null;
}
export interface UnassignedStudentDto {
  user_id: string; display_name: string | null; student_id: string | null; avatar_url: string | null;
}
export interface GroupJoinRequestDto {
  id: string; class_section_id: string; group_id: string; group_name: string;
  enrollment_id: string; user_id: string; requester_profile: ProfileDto | null;
  status: JoinRequestStatus; message: string; review_note: string; created_at: string;
}
export interface GroupTopicDto {
  id: string; group_id: string; class_section_id: string; title: string; summary: string;
  objectives: string; status: "DRAFT" | "PENDING" | "APPROVED" | "REVISION_REQUESTED" | "REJECTED";
  teacher_feedback: string; reviewed_by_user_id: string | null; reviewed_at: string | null; version: number;
}
export const topicStatus: Record<GroupTopicDto["status"], TopicStatus> = {
  DRAFT: "draft", PENDING: "under_review", APPROVED: "approved", REVISION_REQUESTED: "revision_required", REJECTED: "rejected",
};
export interface RecruitmentInput {
  version: number; is_recruiting: boolean; recruitment_note: string; needed_skills: string[];
}
export type RecruitmentCommand = RecruitmentInput & { idempotencyKey: string };
export interface RecruitmentDetailsDto extends GroupDto {
  is_recruiting: boolean; recruitment_note: string; needed_skills: string[];
}
export async function getRecruitmentDetails(client: ApiClient, groupId: string) {
  return (await client.requestEnvelope<RecruitmentDetailsDto>(`${groupPath(groupId)}/`)).data;
}
export interface MemberProfileInput { skills: string[]; responsibility: string }
export interface TopicDraftInput { title: string; summary: string; objectives: string; version?: number }
export interface TopicReviewInput {
  decision: "APPROVED" | "REVISION_REQUESTED" | "REJECTED"; feedback: string; version: number; idempotencyKey: string;
}
function list<T>(client: ApiClient, path: string, filters: Record<string, string | undefined> = {}) {
  return collectAllPages(async (cursor) => {
    const query = new URLSearchParams({ page_size: String(MAX_PAGE_SIZE) });
    if (cursor) query.set("cursor", cursor);
    for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
    const { data, meta } = await client.requestEnvelope<T[], ListMeta>(`${path}?${query}`);
    return { data, meta };
  });
}
export function listOpenGroups(client: ApiClient, classId: string, filters: { search?: string; skill?: string } = {}) {
  return list<OpenGroupDto>(client, `${ROOT}/classes/${encodeURIComponent(classId)}/open-groups/`, filters);
}
export function listUnassignedStudents(client: ApiClient, classId: string) {
  return list<UnassignedStudentDto>(client, `${ROOT}/classes/${encodeURIComponent(classId)}/unassigned-students/`);
}
export function listMyJoinRequests(client: ApiClient, classId: string, status?: JoinRequestStatus) {
  return list<GroupJoinRequestDto>(client, `${ROOT}/classes/${encodeURIComponent(classId)}/my-join-requests/`, { status });
}
export function listGroupJoinRequests(client: ApiClient, groupId: string) {
  return list<GroupJoinRequestDto>(client, `${groupPath(groupId)}/join-requests/`, { status: "PENDING" });
}
export async function createJoinRequest(client: ApiClient, groupId: string, input: { message: string; idempotencyKey: string }) {
  return (await client.requestEnvelope<GroupJoinRequestDto>(`${groupPath(groupId)}/join-requests/`, {
    method: "POST", body: { message: input.message }, idempotencyKey: input.idempotencyKey,
  })).data;
}
export async function actOnJoinRequest(client: ApiClient, input: {
  groupId: string; requestId: string; action: "approve" | "reject" | "cancel"; review_note?: string; idempotencyKey: string;
}) {
  return (await client.requestEnvelope<GroupJoinRequestDto>(`${groupPath(input.groupId)}/join-requests/${encodeURIComponent(input.requestId)}/${input.action}/`, {
    method: "POST", body: input.action === "cancel" ? undefined : { review_note: input.review_note ?? "" }, idempotencyKey: input.idempotencyKey,
  })).data;
}
export async function updateRecruitment(client: ApiClient, groupId: string, input: RecruitmentCommand) {
  const { idempotencyKey, ...body } = input;
  return (await client.requestEnvelope<GroupDto>(`${groupPath(groupId)}/`, { method: "PATCH", body, idempotencyKey })).data;
}
export async function updateMemberProfile(client: ApiClient, groupId: string, input: MemberProfileInput) {
  return (await client.requestEnvelope<MemberDto>(`${groupPath(groupId)}/members/me/`, { method: "PATCH", body: input })).data;
}
export async function getGroupTopic(client: ApiClient, groupId: string) {
  return (await client.requestEnvelope<GroupTopicDto | null>(`${groupPath(groupId)}/topic/`)).data;
}
export async function saveGroupTopic(client: ApiClient, groupId: string, input: TopicDraftInput) {
  return (await client.requestEnvelope<GroupTopicDto>(`${groupPath(groupId)}/topic/`, { method: "PUT", body: input })).data;
}
export async function submitGroupTopic(client: ApiClient, groupId: string, input: { version: number; idempotencyKey: string }) {
  return (await client.requestEnvelope<GroupTopicDto>(`${groupPath(groupId)}/topic/submit/`, {
    method: "POST", body: { version: input.version }, idempotencyKey: input.idempotencyKey,
  })).data;
}
export async function reviewGroupTopic(client: ApiClient, groupId: string, input: TopicReviewInput) {
  const { idempotencyKey, ...body } = input;
  return (await client.requestEnvelope<GroupTopicDto>(`${groupPath(groupId)}/topic/review/`, { method: "POST", body, idempotencyKey })).data;
}
