import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import type { ApiClient } from "@/lib/api/client";
import { classroomKeys, useGroupMutation } from "@/lib/query/classroomHooks";
import { useTeacherCommand } from "@/lib/query/teacherClassHooks";
import * as formation from "@/lib/api/classroom/groupFormationEndpoints";

function useFormationQuery<T>(parts: readonly unknown[], run: (client: ApiClient) => Promise<T>) {
  const client = useApiClient();
  const { user } = useAuth();
  return useQuery({ queryKey: [...classroomKeys.all, user?.id, "formation", ...parts], queryFn: () => run(client) });
}
export function useOpenGroups(classId: string, search: string, skill: string) {
  return useFormationQuery(["open-groups", classId, search, skill], (client) => formation.listOpenGroups(client, classId, { search, skill }));
}
export function useUnassignedStudents(classId: string) {
  return useFormationQuery(["unassigned", classId], (client) => formation.listUnassignedStudents(client, classId));
}
export function useMyJoinRequests(classId: string) {
  return useFormationQuery(["my-requests", classId], (client) => formation.listMyJoinRequests(client, classId, "PENDING"));
}
export function useGroupJoinRequests(groupId: string) {
  return useFormationQuery(["requests", groupId], (client) => formation.listGroupJoinRequests(client, groupId));
}
export function useRequestToJoin(groupId: string) {
  return useGroupMutation((client, input: Parameters<typeof formation.createJoinRequest>[2]) => formation.createJoinRequest(client, groupId, input));
}
export function useJoinRequestAction() {
  return useGroupMutation(formation.actOnJoinRequest);
}
export function useRecruitmentSettings(groupId: string) {
  return useGroupMutation((client, input: formation.RecruitmentCommand) => formation.updateRecruitment(client, groupId, input));
}
export function useMemberProfile(groupId: string) {
  return useGroupMutation((client, input: formation.MemberProfileInput) => formation.updateMemberProfile(client, groupId, input));
}
export function useGroupTopic(groupId: string) {
  return useFormationQuery(["topic", groupId], (client) => formation.getGroupTopic(client, groupId));
}
export function useSaveGroupTopic(groupId: string) {
  return useGroupMutation((client, input: formation.TopicDraftInput) => formation.saveGroupTopic(client, groupId, input));
}
export function useSubmitGroupTopic(groupId: string) {
  return useGroupMutation((client, input: Parameters<typeof formation.submitGroupTopic>[2]) => formation.submitGroupTopic(client, groupId, input));
}
export function useReviewGroupTopic(groupId: string) {
  return useTeacherCommand((client, input: formation.TopicReviewInput) => formation.reviewGroupTopic(client, groupId, input));
}
export function useRecruitmentDetails(groupId: string) {
  return useFormationQuery(["recruitment", groupId], (client) => formation.getRecruitmentDetails(client, groupId));
}
