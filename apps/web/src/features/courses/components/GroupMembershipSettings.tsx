import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { CourseDetail, TeamMember } from "@/features/courses/types";
import { groupFormationErrorMessage, parseSkillList, validSkillList } from "@/features/courses/lib/groupFormationErrors";
import { FormationQueryError } from "@/features/courses/components/GroupFormationDirectory";
import { useGroupJoinRequests, useJoinRequestAction, useMemberProfile, useRecruitmentDetails, useRecruitmentSettings } from "@/lib/query/groupFormationHooks";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import type { GroupJoinRequestDto, RecruitmentInput } from "@/lib/api/classroom/groupFormationEndpoints";

function JoinRequestReview({ request, full, canApprove }: Readonly<{ request: GroupJoinRequestDto; full: boolean; canApprove: boolean }>) {
  const [note, setNote] = useState("");
  const mutation = useJoinRequestAction();
  const intent = useRef<{ payload: string; key: string } | null>(null);
  const review = (action: "approve" | "reject") => {
    const body = { groupId: request.group_id, requestId: request.id, action, review_note: note.trim() };
    const payload = JSON.stringify(body);
    if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
    mutation.mutate({ ...body, idempotencyKey: intent.current.key }, {
      onSuccess: () => { intent.current = null; toast.success(action === "approve" ? "Đã duyệt yêu cầu gia nhập nhóm." : "Đã từ chối yêu cầu gia nhập nhóm."); },
      onError: (error) => toast.error(groupFormationErrorMessage(error)),
    });
  };
  return <article className="space-y-2 rounded-lg border p-4">
    <h3 className="font-semibold">{typeof request.requester_profile?.display_name === "string" ? request.requester_profile.display_name : "Sinh viên chưa có tên"}</h3>
    <p className="whitespace-pre-wrap text-sm">{request.message}</p>
    <Label htmlFor={`review-note-${request.id}`}>Ghi chú phản hồi</Label><Textarea id={`review-note-${request.id}`} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} />
    <div className="flex gap-2"><Button disabled={mutation.isPending || full || !canApprove} onClick={() => review("approve")}>Duyệt gia nhập</Button><Button variant="outline" disabled={mutation.isPending} onClick={() => review("reject")}>Từ chối gia nhập</Button></div>
    {full ? <p className="text-sm text-muted-foreground">Nhóm đã đủ thành viên, không thể duyệt thêm.</p> : null}
    {canApprove ? null : <p className="text-sm text-muted-foreground">Lớp đã chốt lập nhóm nên không duyệt thêm thành viên được. Hãy liên hệ Giảng viên nếu cần thay đổi.</p>}
  </article>;
}
export function GroupJoinRequestInbox({ team, canApprove }: Readonly<{ team: NonNullable<CourseDetail["team"]>; canApprove: boolean }>) {
  const requests = useGroupJoinRequests(team.teamId);
  return <section aria-label="Duyệt yêu cầu gia nhập" className="space-y-3"><h2 className="text-lg font-semibold">Yêu cầu gia nhập nhóm</h2>
    {requests.isPending ? <p role="status">Đang tải yêu cầu…</p> : requests.isError ? <FormationQueryError retry={() => void requests.refetch()} /> : requests.data.length === 0 ? <p className="text-sm text-muted-foreground">Không có yêu cầu đang chờ duyệt.</p> : requests.data.map((request) => <JoinRequestReview key={request.id} request={request} canApprove={canApprove} full={team.memberCount >= team.maxMembers} />)}
  </section>;
}
function RecruitmentForm({ groupId, initial }: Readonly<{ groupId: string; initial: RecruitmentInput }>) {
  const [recruiting, setRecruiting] = useState(initial.is_recruiting);
  const [note, setNote] = useState(initial.recruitment_note);
  const [skillsText, setSkillsText] = useState(initial.needed_skills.join(", "));
  const [error, setError] = useState("");
  const mutation = useRecruitmentSettings(groupId);
  // Gửi lại đúng nội dung (sau lỗi mạng) thì dùng lại khóa; đổi nội dung thì cấp khóa mới.
  const intent = useRef<{ payload: string; key: string } | null>(null);
  return <form className="space-y-3 rounded-lg border p-4" onSubmit={(event) => {
    event.preventDefault(); const skills = parseSkillList(skillsText);
    if (!validSkillList(skills)) { setError("Nhập tối đa 10 kỹ năng, mỗi kỹ năng không quá 50 ký tự."); return; }
    setError("");
    const body = { version: initial.version, is_recruiting: recruiting, recruitment_note: note.trim(), needed_skills: skills };
    const payload = JSON.stringify(body);
    if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
    mutation.mutate({ ...body, idempotencyKey: intent.current.key }, {
      onSuccess: () => { intent.current = null; toast.success("Đã lưu cấu hình tuyển thành viên."); }, onError: (failure) => setError(groupFormationErrorMessage(failure)),
    });
  }}>
    <h2 className="text-lg font-semibold">Tuyển thành viên</h2>
    <label className="flex items-center gap-2"><input type="checkbox" checked={recruiting} onChange={(event) => setRecruiting(event.target.checked)} />Mở tuyển thành viên</label>
    <Label htmlFor="recruitment-note">Ghi chú tuyển thành viên</Label><Textarea id="recruitment-note" maxLength={1000} value={note} onChange={(event) => setNote(event.target.value)} />
    <Label htmlFor="needed-skills">Kỹ năng cần tuyển (ngăn cách bằng dấu phẩy)</Label><Input id="needed-skills" value={skillsText} onChange={(event) => setSkillsText(event.target.value)} />
    {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}<Button disabled={mutation.isPending}>Lưu tuyển thành viên</Button>
  </form>;
}
export function GroupRecruitmentSettings({ groupId }: Readonly<{ groupId: string }>) {
  const details = useRecruitmentDetails(groupId);
  if (details.isPending) return <p role="status">Đang tải cấu hình tuyển…</p>;
  if (details.isError) return <FormationQueryError retry={() => void details.refetch()} />;
  return <RecruitmentForm key={details.data.source_version} groupId={groupId} initial={{ version: details.data.source_version, is_recruiting: details.data.is_recruiting, recruitment_note: details.data.recruitment_note, needed_skills: details.data.needed_skills }} />;
}
export function MemberProfileSettings({ groupId, member }: Readonly<{ groupId: string; member: TeamMember }>) {
  const [skillsText, setSkillsText] = useState(member.skill);
  const [responsibility, setResponsibility] = useState(member.responsibility);
  const [error, setError] = useState("");
  const mutation = useMemberProfile(groupId);
  return <form className="space-y-3 rounded-lg border p-4" onSubmit={(event) => {
    event.preventDefault(); const skills = parseSkillList(skillsText);
    if (!validSkillList(skills)) { setError("Nhập tối đa 10 kỹ năng, mỗi kỹ năng không quá 50 ký tự."); return; }
    setError(""); mutation.mutate({ skills, responsibility: responsibility.trim() }, {
      onSuccess: () => toast.success("Đã cập nhật kỹ năng và trách nhiệm của bạn."), onError: (failure) => setError(groupFormationErrorMessage(failure)),
    });
  }}><h2 className="text-lg font-semibold">Hồ sơ của bạn trong nhóm</h2>
    <Label htmlFor="member-skills">Kỹ năng (ngăn cách bằng dấu phẩy)</Label><Input id="member-skills" value={skillsText} onChange={(event) => setSkillsText(event.target.value)} />
    <Label htmlFor="member-responsibility">Trách nhiệm trong nhóm</Label><Textarea id="member-responsibility" maxLength={200} value={responsibility} onChange={(event) => setResponsibility(event.target.value)} />
    {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}<Button disabled={mutation.isPending}>Lưu hồ sơ nhóm</Button>
  </form>;
}
