import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/features/auth/AuthProvider";
import { useApiClient } from "@/lib/api/ApiClientProvider";
import { uploadAttachment } from "@/lib/api/work/attachmentUpload";
import {
  createComment,
  deleteAttachment,
  deleteComment,
  getAttachmentDownloadUrl,
  listAttachments,
  listProjectComments,
  listTaskActivities,
  listTaskComments,
  patchComment,
  type AttachmentTarget,
  type CommentInput,
  type CommentTarget,
} from "@/lib/api/work/endpoints";

function useUserId(): string {
  const { user } = useAuth();
  if (!user) throw new Error("Hook Work chỉ dùng được khi đã đăng nhập.");
  return user.id;
}

/** Nằm dưới `["work", userId]` nên cũng bị `invalidateQueries(workKeys.all)` làm mới. */
export const workCollabKeys = {
  comments: (userId: string) => ["work", userId, "comments"] as const,
  commentsOf: (userId: string, target: CommentTarget) =>
    ["work", userId, "comments", "taskId" in target ? `task:${target.taskId}` : `project:${target.projectId}`] as const,
  activities: (userId: string, taskId: string) => ["work", userId, "activities", taskId] as const,
  attachments: (userId: string, target: AttachmentTarget) =>
    ["work", userId, "attachments", "taskId" in target ? `task:${target.taskId}` : `project:${target.projectId}`] as const,
};

export function useComments(target: CommentTarget, enabled = true) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: workCollabKeys.commentsOf(userId, target),
    queryFn: () => ("taskId" in target ? listTaskComments(client, target.taskId) : listProjectComments(client, target.projectId)),
    enabled,
  });
}

export function useTaskActivities(taskId: string) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: workCollabKeys.activities(userId, taskId),
    queryFn: () => listTaskActivities(client, taskId),
  });
}

export function useAttachments(target: AttachmentTarget) {
  const client = useApiClient();
  const userId = useUserId();
  return useQuery({
    queryKey: workCollabKeys.attachments(userId, target),
    queryFn: () => listAttachments(client, target),
  });
}

/** Chỉ làm mới các khóa cộng tác: bình luận/tệp không đổi workspace nên không tải lại cả dự án. */
function useCollabMutation<V, R>(run: (variables: V) => Promise<R>, scopes: ReadonlyArray<"comments" | "activities" | "attachments">) {
  const queryClient = useQueryClient();
  const userId = useUserId();
  return useMutation({
    mutationFn: run,
    onSuccess: () => Promise.all(scopes.map((scope) => queryClient.invalidateQueries({ queryKey: ["work", userId, scope] }))),
  });
}

export function useCreateComment(target: CommentTarget) {
  const client = useApiClient();
  return useCollabMutation((input: CommentInput) => createComment(client, target, input), ["comments", "activities"]);
}

export function usePatchComment() {
  const client = useApiClient();
  return useCollabMutation((input: CommentInput & { commentId: string }) =>
    patchComment(client, input.commentId, input), ["comments", "activities"]);
}

export function useDeleteComment() {
  const client = useApiClient();
  return useCollabMutation((commentId: string) => deleteComment(client, commentId), ["comments", "activities"]);
}

export function useUploadAttachment(target: AttachmentTarget) {
  const client = useApiClient();
  return useCollabMutation((file: File) => uploadAttachment(client, target, file), ["attachments"]);
}

export function useDeleteAttachment(target: AttachmentTarget) {
  const client = useApiClient();
  return useCollabMutation((attachmentId: string) => deleteAttachment(client, target, attachmentId), ["attachments"]);
}

/** Không cache: liên kết tải chỉ có hạn 300 giây. */
export function useAttachmentDownload(target: AttachmentTarget) {
  const client = useApiClient();
  return useMutation({ mutationFn: (attachmentId: string) => getAttachmentDownloadUrl(client, target, attachmentId) });
}
