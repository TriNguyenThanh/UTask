import { useRef, useState } from "react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { FormationQueryError } from "@/features/courses/components/GroupFormationDirectory";
import { groupFormationErrorMessage } from "@/features/courses/lib/groupFormationErrors";
import { TOPIC_STATUS } from "@/features/courses/lib/topicStatus";
import { topicStatus, type GroupTopicDto, type TopicReviewInput } from "@/lib/api/classroom/groupFormationEndpoints";
import { newIdempotencyKey } from "@/lib/api/idempotency";
import { useGroupTopic, useReviewGroupTopic, useSaveGroupTopic, useSubmitGroupTopic } from "@/lib/query/groupFormationHooks";

function TopicDraftForm({ groupId, topic }: Readonly<{ groupId: string; topic: GroupTopicDto | null }>) {
  const [title, setTitle] = useState(topic?.title ?? "");
  const [summary, setSummary] = useState(topic?.summary ?? "");
  const [objectives, setObjectives] = useState(topic?.objectives ?? "");
  const [error, setError] = useState("");
  const save = useSaveGroupTopic(groupId);
  return <form className="space-y-3" onSubmit={(event) => {
    event.preventDefault();
    if (!title.trim() || !summary.trim()) { setError("Hãy nhập tên và tóm tắt đề tài."); return; }
    setError(""); save.mutate({ title: title.trim(), summary: summary.trim(), objectives: objectives.trim(), ...(topic ? { version: topic.version } : {}) }, {
      onSuccess: () => toast.success("Đã lưu bản nháp đề tài."), onError: (failure) => setError(groupFormationErrorMessage(failure)),
    });
  }}>
    <Label htmlFor="topic-title">Tên đề tài</Label><Input id="topic-title" required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} />
    <Label htmlFor="topic-summary">Tóm tắt đề tài</Label><Textarea id="topic-summary" required maxLength={5000} value={summary} onChange={(event) => setSummary(event.target.value)} />
    <Label htmlFor="topic-objectives">Mục tiêu đề tài</Label><Textarea id="topic-objectives" maxLength={5000} value={objectives} onChange={(event) => setObjectives(event.target.value)} />
    {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}<Button disabled={save.isPending}>Lưu bản nháp</Button>
  </form>;
}
function TopicReviewForm({ groupId, topic }: Readonly<{ groupId: string; topic: GroupTopicDto }>) {
  const [decision, setDecision] = useState<TopicReviewInput["decision"]>("APPROVED");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const review = useReviewGroupTopic(groupId);
  const intent = useRef<{ payload: string; key: string } | null>(null);
  return <form className="space-y-3" onSubmit={(event) => {
    event.preventDefault();
    if (decision !== "APPROVED" && !feedback.trim()) { setError("Hãy nhập phản hồi khi yêu cầu chỉnh sửa hoặc từ chối đề tài."); return; }
    const body = { version: topic.version, decision, feedback: feedback.trim() };
    const payload = JSON.stringify(body);
    if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
    setError(""); review.mutate({ ...body, idempotencyKey: intent.current.key }, {
      onSuccess: () => { intent.current = null; toast.success("Đã lưu kết quả xét duyệt đề tài."); }, onError: (failure) => setError(groupFormationErrorMessage(failure)),
    });
  }}>
    <Label htmlFor="topic-decision">Kết quả xét duyệt</Label><select id="topic-decision" className="block w-full rounded-md border bg-background p-2 text-sm" value={decision} onChange={(event) => setDecision(event.target.value as TopicReviewInput["decision"])}>
      <option value="APPROVED">Phê duyệt</option><option value="REVISION_REQUESTED">Yêu cầu chỉnh sửa</option><option value="REJECTED">Từ chối</option>
    </select>
    <Label htmlFor="topic-feedback">Phản hồi cho nhóm</Label><Textarea id="topic-feedback" required={decision !== "APPROVED"} maxLength={5000} value={feedback} onChange={(event) => setFeedback(event.target.value)} />
    {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}<Button disabled={review.isPending}>Lưu kết quả xét duyệt</Button>
  </form>;
}
export function GroupTopicSection({ groupId, mode }: Readonly<{ groupId: string; mode: "leader" | "member" | "teacher" }>) {
  const query = useGroupTopic(groupId);
  const submit = useSubmitGroupTopic(groupId);
  const intent = useRef<{ payload: string; key: string } | null>(null);
  if (query.isPending) return <p role="status">Đang tải đề tài nhóm…</p>;
  if (query.isError) return <FormationQueryError retry={() => void query.refetch()} />;
  const topic = query.data;
  const presentation = topic ? TOPIC_STATUS[topicStatus[topic.status]] : null;
  const editable = !topic || ["DRAFT", "REVISION_REQUESTED", "REJECTED"].includes(topic.status);
  return <section aria-label="Đề tài đồ án" className="space-y-4 rounded-lg border p-4">
    <h2 className="text-lg font-semibold">Đề tài đồ án</h2>
    {topic && presentation ? <>
      <Badge variant="outline" className={presentation.className}>{topic.status === "DRAFT" ? "BẢN NHÁP" : presentation.label}</Badge><h3 className="font-semibold">{topic.title}</h3>
      <p className="whitespace-pre-wrap text-sm">{topic.summary}</p><p className="whitespace-pre-wrap text-sm">{topic.objectives}</p>
      {topic.teacher_feedback ? <div className="border-l-2 pl-3"><h4 className="font-medium">Phản hồi của Giảng viên</h4><p className="whitespace-pre-wrap text-sm">{topic.teacher_feedback}</p></div> : null}
    </> : <p className="text-sm text-muted-foreground">Nhóm chưa có đề tài.</p>}
    {mode === "leader" && editable ? <TopicDraftForm key={topic?.version ?? "empty"} groupId={groupId} topic={topic} /> : null}
    {mode === "leader" && topic?.status === "DRAFT" ? <Button variant="outline" disabled={submit.isPending} onClick={() => {
      const payload = JSON.stringify({ groupId, version: topic.version });
      if (intent.current?.payload !== payload) intent.current = { payload, key: newIdempotencyKey() };
      submit.mutate({ version: topic.version, idempotencyKey: intent.current.key }, {
        onSuccess: () => { intent.current = null; toast.success("Đã gửi đề tài cho Giảng viên xét duyệt."); }, onError: (error) => toast.error(groupFormationErrorMessage(error)),
      });
    }}>Nộp đề tài đã lưu</Button> : null}
    {mode === "teacher" && topic?.status === "PENDING" ? <TopicReviewForm key={topic.version} groupId={groupId} topic={topic} /> : null}
  </section>;
}
