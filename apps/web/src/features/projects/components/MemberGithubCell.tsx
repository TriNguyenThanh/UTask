import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api/errors";
import type { ProjectMemberDto } from "@/lib/api/work/dto";
import { useDeclareGithubUsername, useRequestGithubVerification } from "@/lib/query/workSprintHooks";

const USERNAME_MAX = 100;

/** Lời nhắn cho người dùng; chỉ giữ câu của máy chủ khi nó là lý do nghiệp vụ (đã xác thực, dự án lưu trữ). */
function githubErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "INVALID_OPERATION" && error.message) return error.message;
    if (error.code === "VALIDATION_ERROR") return "Tên tài khoản GitHub không hợp lệ.";
    if (error.code === "MEMBER_NOT_ACTIVE") return "Thành viên này không còn trong dự án.";
    if (error.status === 0) return "Mất kết nối đến máy chủ. Hãy thử lại.";
    if (error.status === 403) return "Bạn không có quyền thực hiện thao tác này.";
  }
  return "Chưa lưu được. Vui lòng thử lại.";
}

/**
 * Ô GitHub của một thành viên: hiện tên đã khai báo và trạng thái xác minh. Thành viên tự khai báo tên của mình
 * (backend từ chối khai hộ người khác và từ chối đổi tên đã xác thực); Leader nhắc thành viên chưa xác thực.
 */
export function MemberGithubCell({
  projectId,
  member,
  isSelf,
  isLeader,
  canWrite,
}: Readonly<{
  projectId: string;
  member: ProjectMemberDto;
  isSelf: boolean;
  isLeader: boolean;
  /** Dự án chưa lưu trữ và người xem là thành viên (giảng viên chỉ xem). */
  canWrite: boolean;
}>) {
  const declare = useDeclareGithubUsername(projectId);
  const remind = useRequestGithubVerification(projectId);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(member.github_username ?? "");
  const [reminded, setReminded] = useState(false);

  const trimmed = text.trim().replace(/^@/, "");
  const valid = trimmed.length > 0 && trimmed.length <= USERNAME_MAX;
  const canDeclare = canWrite && isSelf && !member.is_github_verified;
  const canRemind = canWrite && isLeader && !isSelf && !member.is_github_verified && member.status === "ACTIVE";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    declare.mutate(
      { userId: member.user_id, username: trimmed },
      {
        onSuccess: () => {
          setEditing(false);
          toast.success("Đã ghi nhận tài khoản GitHub của bạn.");
        },
      },
    );
  }

  function startEditing() {
    setText(member.github_username ?? "");
    declare.reset();
    setEditing(true);
  }

  if (editing) {
    return (
      <form className="flex flex-wrap items-center gap-2" onSubmit={submit}>
        <Input
          value={text}
          className="h-8 w-44"
          maxLength={USERNAME_MAX + 1}
          autoComplete="off"
          aria-label="Tên tài khoản GitHub"
          aria-invalid={text !== "" && !valid ? true : undefined}
          disabled={declare.isPending}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit" size="sm" disabled={!valid || declare.isPending}>
          Lưu
        </Button>
        <Button type="button" size="sm" variant="outline" disabled={declare.isPending} onClick={() => setEditing(false)}>
          Hủy
        </Button>
        {declare.error ? (
          <span role="alert" className="w-full text-xs text-destructive">
            {githubErrorMessage(declare.error)}
          </span>
        ) : null}
      </form>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {member.github_username ? (
        <>
          <span>@{member.github_username}</span>
          <Badge variant={member.is_github_verified ? "default" : "secondary"}>
            {member.is_github_verified ? "Đã xác minh" : "Chưa xác minh"}
          </Badge>
        </>
      ) : (
        <span className="text-muted-foreground">Chưa khai báo</span>
      )}
      {canDeclare ? (
        <Button type="button" size="sm" variant="outline" onClick={startEditing}>
          {member.github_username ? "Sửa" : "Khai báo"}
        </Button>
      ) : null}
      {canRemind ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={remind.isPending || reminded}
          onClick={() =>
            remind.mutate(member.user_id, {
              onSuccess: () => {
                setReminded(true);
                toast.success("Đã ghi nhận yêu cầu nhắc thành viên xác minh GitHub.");
              },
            })
          }
        >
          {reminded ? "Đã nhắc" : "Nhắc xác minh"}
        </Button>
      ) : null}
      {remind.error ? (
        <span role="alert" className="w-full text-xs text-destructive">
          {githubErrorMessage(remind.error)}
        </span>
      ) : null}
    </div>
  );
}
