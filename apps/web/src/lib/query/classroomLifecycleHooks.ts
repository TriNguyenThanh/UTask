import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { listEnrollments } from "@/lib/api/classroom/endpoints";
import { archiveGroup, reactivateEnrollment, unlockGrouping, type ReasonCommand, type VersionedReasonCommand } from "@/lib/api/classroom/lifecycleEndpoints";
import { classroomKeys } from "@/lib/query/classroomHooks";
import { useTeacherCommand } from "@/lib/query/teacherClassHooks";

export function useUnlockGrouping(classId: string) {
  return useTeacherCommand((client, input: VersionedReasonCommand) => unlockGrouping(client, classId, input));
}

export function useReactivateEnrollment(classId: string) {
  return useTeacherCommand((client, input: ReasonCommand & { enrollmentId: string }) => reactivateEnrollment(client, classId, input.enrollmentId, input));
}

export function useArchiveGroup(groupId: string) {
  return useTeacherCommand((client, input: VersionedReasonCommand) => archiveGroup(client, groupId, input));
}

export function useInactiveEnrollments(classId: string) {
  const client = useApiClient();
  const { user } = useAuth();
  return useQuery({
    queryKey: [...classroomKeys.all, user?.id, "inactive-enrollments", classId],
    queryFn: async () => {
      const [left, removed] = await Promise.all([listEnrollments(client, classId, "LEFT"), listEnrollments(client, classId, "REMOVED")]);
      return [...left, ...removed];
    },
  });
}
