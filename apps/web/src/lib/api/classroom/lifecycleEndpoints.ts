import type { ApiClient } from "@/lib/api/client";
import type { ClassDto, EnrollmentDto, GroupDto } from "@/lib/api/classroom/dto";

export interface ReasonCommand { reason: string; idempotencyKey: string }
export interface VersionedReasonCommand extends ReasonCommand { version: number }

export async function unlockGrouping(client: ApiClient, classId: string, input: VersionedReasonCommand) {
  const { data } = await client.requestEnvelope<ClassDto>(`/api/classroom/classes/${encodeURIComponent(classId)}/unlock-grouping/`, {
    method: "POST", body: { version: input.version, reason: input.reason }, idempotencyKey: input.idempotencyKey,
  });
  return data;
}

export async function reactivateEnrollment(client: ApiClient, classId: string, enrollmentId: string, input: ReasonCommand) {
  const { data } = await client.requestEnvelope<EnrollmentDto>(`/api/classroom/classes/${encodeURIComponent(classId)}/enrollments/${encodeURIComponent(enrollmentId)}/reactivate/`, {
    method: "POST", body: { reason: input.reason }, idempotencyKey: input.idempotencyKey,
  });
  return data;
}

export async function archiveGroup(client: ApiClient, groupId: string, input: VersionedReasonCommand) {
  const { data } = await client.requestEnvelope<GroupDto>(`/api/classroom/groups/${encodeURIComponent(groupId)}/`, {
    method: "PATCH", body: { version: input.version, status: "ARCHIVED", reason: input.reason }, idempotencyKey: input.idempotencyKey,
  });
  return data;
}
