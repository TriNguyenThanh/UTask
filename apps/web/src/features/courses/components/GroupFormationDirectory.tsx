import { useRef, useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { EmptyState } from "@/components/feedback/EmptyState";
import type { OpenGroupDto } from "@/lib/api/classroom/groupFormationEndpoints";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import { useJoinRequestAction, useMyJoinRequests, useOpenGroups, useRequestToJoin, useUnassignedStudents } from "@/lib/query/groupFormationHooks";
import { groupFormationErrorMessage } from "@/features/courses/lib/groupFormationErrors";

export function FormationQueryError({ retry }: Readonly<{ retry: () => void }>) {
  return <div role="alert" className="space-y-2"><p>Không tải được dữ liệu. Vui lòng thử lại.</p><Button variant="outline" onClick={retry}>Thử lại</Button></div>;
}
function RecruitingGroup({ group, blocked, canJoin }: Readonly<{ group: OpenGroupDto; blocked: boolean; canJoin: boolean }>) {
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState(false);
  const mutation = useRequestToJoin(group.id);
  const intent = useRef<{ payload: string; key: string } | null>(null);
  return <article className="space-y-3 rounded-lg border p-4">
    <h3 className="font-semibold">{group.name}</h3>
    <p className="text-sm">Trưởng nhóm: {typeof group.leader_profile?.display_name === "string" ? group.leader_profile.display_name : "Chưa có thông tin"} · {group.member_count}/{group.max_size} thành viên</p>
    <p className="whitespace-pre-wrap text-sm">{group.recruitment_note}</p>
    <p className="text-sm text-muted-foreground">Kỹ năng cần: {group.needed_skills.join(", ") || "Không yêu cầu"}</p>
    {editing ? <form className="space-y-2" onSubmit={(event) => {
      event.preventDefault();
      const payload = JSON.stringify({ groupId: group.id, message: message.trim() });
      if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
      mutation.mutate({ message: message.trim(), idempotencyKey: intent.current.key }, {
        onSuccess: () => { intent.current = null; setEditing(false); toast.success("Đã gửi yêu cầu gia nhập nhóm."); },
        onError: (error) => toast.error(groupFormationErrorMessage(error)),
      });
    }}>
      <Label htmlFor={`join-message-${group.id}`}>Lời nhắn đến Trưởng nhóm</Label>
      <Textarea id={`join-message-${group.id}`} maxLength={500} value={message} onChange={(event) => setMessage(event.target.value)} />
      <div className="flex gap-2"><Button disabled={mutation.isPending}>Gửi yêu cầu</Button><Button type="button" variant="outline" disabled={mutation.isPending} onClick={() => setEditing(false)}>Đóng</Button></div>
    </form> : <Button disabled={!canJoin || blocked || group.my_request_status === "PENDING"} title={canJoin ? undefined : "Lớp đã chốt lập nhóm nên chưa gia nhập được nhóm khác. Hãy liên hệ Giảng viên nếu cần đổi nhóm."} onClick={() => setEditing(true)}>{group.my_request_status === "PENDING" ? "Đang chờ duyệt" : "Xin gia nhập"}</Button>}
  </article>;
}
export function PendingJoinRequests({ classId }: Readonly<{ classId: string }>) {
  const requests = useMyJoinRequests(classId);
  const action = useJoinRequestAction();
  const intent = useRef<{ payload: string; key: string } | null>(null);
  if (requests.isPending) return <p role="status">Đang tải yêu cầu gia nhập…</p>;
  if (requests.isError) return <FormationQueryError retry={() => void requests.refetch()} />;
  if (requests.data.length === 0) {
    return <EmptyState description="Yêu cầu gia nhập của bạn đã được xử lý. Hãy tải lại trang để xem nhóm hiện tại." action={<Button variant="outline" onClick={() => void requests.refetch()}>Tải lại</Button>} />;
  }
  return <section aria-label="Yêu cầu của bạn" className="space-y-3">{requests.data.map((request) => <article key={request.id} className="space-y-3 rounded-lg border p-4">
    <h2 className="font-semibold">{request.group_name}</h2><p>Đang chờ Trưởng nhóm duyệt</p>
    <p className="text-sm">Đã gửi lúc {new Date(request.created_at).toLocaleString("vi-VN")}</p>
    <Button variant="outline" disabled={action.isPending} onClick={() => {
      const payload = JSON.stringify({ groupId: request.group_id, requestId: request.id, action: "cancel" });
      if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
      action.mutate({ groupId: request.group_id, requestId: request.id, action: "cancel", idempotencyKey: intent.current.key }, {
        onSuccess: () => { intent.current = null; toast.success("Đã hủy yêu cầu gia nhập nhóm."); }, onError: (error) => toast.error(groupFormationErrorMessage(error)),
      });
    }}>Hủy yêu cầu</Button>
  </article>)}</section>;
}
export function GroupFormationDirectory({ classId, canJoin }: Readonly<{ classId: string; canJoin: boolean }>) {
  const [search, setSearch] = useState("");
  const [skill, setSkill] = useState("");
  const [filters, setFilters] = useState({ search: "", skill: "" });
  const [studentSearch, setStudentSearch] = useState("");
  const groups = useOpenGroups(classId, filters.search, filters.skill);
  const students = useUnassignedStudents(classId);
  const requests = useMyJoinRequests(classId);
  const needle = studentSearch.trim().toLocaleLowerCase("vi");
  const filteredStudents = students.data?.filter((student) => `${student.display_name ?? ""} ${student.student_id ?? ""}`.toLocaleLowerCase("vi").includes(needle));
  return <div className="space-y-6">
    <section aria-labelledby="recruiting-groups-heading" className="space-y-3">
      <h2 id="recruiting-groups-heading" className="text-lg font-semibold">Nhóm đang tuyển thành viên</h2>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => { event.preventDefault(); setFilters({ search: search.trim(), skill: skill.trim() }); }}>
        <div className="space-y-1"><Label htmlFor="group-search">Tên nhóm hoặc ghi chú tuyển</Label><Input id="group-search" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
        <div className="space-y-1"><Label htmlFor="group-skill">Kỹ năng cần tuyển</Label><Input id="group-skill" value={skill} onChange={(event) => setSkill(event.target.value)} /></div>
        <Button type="submit">Tìm nhóm</Button>
      </form>
      {requests.isError ? <FormationQueryError retry={() => void requests.refetch()} /> : null}
      {groups.isPending ? <p role="status">Đang tải nhóm đang tuyển…</p> : groups.isError ? <FormationQueryError retry={() => void groups.refetch()} /> : groups.data.length === 0 ? <EmptyState description="Không có nhóm đang tuyển phù hợp." /> : <div className="grid gap-3 md:grid-cols-2">{groups.data.map((group) => <RecruitingGroup key={group.id} group={group} canJoin={canJoin} blocked={!requests.isSuccess || requests.data.length > 0} />)}</div>}
    </section>
    <section aria-labelledby="unassigned-students-heading" className="space-y-3">
      <h2 id="unassigned-students-heading" className="text-lg font-semibold">Sinh viên chưa có nhóm</h2>
      <Label htmlFor="student-search">Tìm theo tên hoặc MSSV</Label><Input id="student-search" value={studentSearch} onChange={(event) => setStudentSearch(event.target.value)} />
      {students.isPending ? <p role="status">Đang tải sinh viên chưa có nhóm…</p> : students.isError ? <FormationQueryError retry={() => void students.refetch()} /> : filteredStudents?.length === 0 ? <EmptyState description="Không có sinh viên chưa có nhóm phù hợp." /> : <ul className="divide-y rounded-lg border">{filteredStudents?.map((student) => <li key={student.user_id} className="p-3 text-sm">{student.display_name || "Chưa có tên"} · {student.student_id || "Chưa có MSSV"}</li>)}</ul>}
    </section>
  </div>;
}
