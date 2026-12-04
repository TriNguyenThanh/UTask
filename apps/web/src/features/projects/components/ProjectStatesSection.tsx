import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { settingsWriteErrorMessage } from "@/features/projects/lib/settingsErrors";
import {
  nextSequence,
  sequenceForMove,
  STATE_GROUP_LABELS,
  STATE_GROUPS,
  validateStateForm,
} from "@/features/projects/lib/stateForm";
import type { StateDto, StateGroupDto } from "@/lib/api/work/dto";
import { useCreateState, useDeleteState, usePatchState, useStatesReal } from "@/lib/query/workMetaHooks";

const DEFAULT_COLOR = "#94a3b8";
const SELECT_CLASS = "h-9 rounded-md border border-input bg-background px-2 text-sm";

/** Cột trạng thái của Board: thêm, đổi tên/màu/nhóm, đổi thứ tự, đặt mặc định, xóa kèm chuyển task. Chỉ Trưởng nhóm. */
export function ProjectStatesSection({ projectId, canEdit }: Readonly<{ projectId: string; canEdit: boolean }>) {
  const query = useStatesReal(projectId);
  const create = useCreateState(projectId);
  const patch = usePatchState(projectId);
  const remove = useDeleteState(projectId);

  const [editing, setEditing] = useState<StateDto | null>(null);
  const [name, setName] = useState("");
  const [color, setColor] = useState(DEFAULT_COLOR);
  const [group, setGroup] = useState<StateGroupDto>("UNSTARTED");
  const [formError, setFormError] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<StateDto | null>(null);
  const [target, setTarget] = useState("");

  const states = [...(query.data ?? [])].sort((a, b) => a.sequence - b.sequence);
  const busy = create.isPending || patch.isPending;
  const error = formError ?? [create.error, patch.error, remove.error].filter(Boolean).map(settingsWriteErrorMessage)[0];

  function reset() {
    setEditing(null);
    setName("");
    setColor(DEFAULT_COLOR);
    setGroup("UNSTARTED");
    setFormError(null);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const invalid = validateStateForm({ name, color });
    setFormError(invalid);
    if (invalid) return;
    const fields = { name: name.trim(), color, group };
    if (editing) patch.mutate({ stateId: editing.id, ...fields }, { onSuccess: reset });
    else create.mutate({ ...fields, sequence: nextSequence(states) }, { onSuccess: reset });
  }

  function move(state: StateDto, direction: -1 | 1) {
    const sequence = sequenceForMove(states, state.id, direction);
    if (sequence !== null) patch.mutate({ stateId: state.id, sequence });
  }

  function openDelete(state: StateDto) {
    const others = states.filter((candidate) => candidate.id !== state.id);
    setTarget((others.find((candidate) => candidate.is_default) ?? others[0])?.id ?? "");
    setToDelete(state);
  }

  function confirmDelete() {
    if (!toDelete || !target) return;
    remove.mutate(
      { stateId: toDelete.id, targetStateId: target },
      {
        onSuccess: (result) => toast.success(`Đã xóa trạng thái, chuyển ${result.migrated_tasks_count} công việc.`),
        onSettled: () => setToDelete(null),
      },
    );
  }

  return (
    <section className="rounded-md border bg-card" aria-labelledby="project-states-heading">
      <div className="border-b px-4 py-3">
        <h2 id="project-states-heading" className="font-semibold">Trạng thái công việc</h2>
        <p className="text-xs text-muted-foreground">Mỗi trạng thái là một cột trên Bảng công việc.</p>
      </div>
      <div className="space-y-3 p-4">
        {error ? (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        ) : null}
        {query.isPending ? <p className="text-xs text-muted-foreground">Đang tải trạng thái…</p> : null}
        {query.isError ? <p className="text-sm text-destructive" role="alert">Không tải được danh sách trạng thái.</p> : null}
        <ol className="space-y-1.5" aria-label="Danh sách trạng thái">
          {states.map((state, index) => (
            <li key={state.id} className="flex flex-wrap items-center gap-2 text-sm">
              <span className="size-3 shrink-0 rounded-full" style={{ backgroundColor: state.color }} aria-hidden />
              <span className="min-w-0 flex-1 truncate font-medium">{state.name}</span>
              <Badge variant="secondary">{STATE_GROUP_LABELS[state.group]}</Badge>
              {state.is_default ? <Badge>Mặc định</Badge> : null}
              {canEdit ? (
                <span className="flex items-center gap-1">
                  <Button type="button" variant="ghost" size="xs" disabled={index === 0 || patch.isPending} aria-label={`Đưa ${state.name} lên`} onClick={() => move(state, -1)}>
                    Lên
                  </Button>
                  <Button type="button" variant="ghost" size="xs" disabled={index === states.length - 1 || patch.isPending} aria-label={`Đưa ${state.name} xuống`} onClick={() => move(state, 1)}>
                    Xuống
                  </Button>
                  {!state.is_default ? (
                    <Button type="button" variant="ghost" size="xs" disabled={patch.isPending} aria-label={`Đặt ${state.name} làm mặc định`} onClick={() => patch.mutate({ stateId: state.id, isDefault: true })}>
                      Đặt mặc định
                    </Button>
                  ) : null}
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    aria-label={`Sửa trạng thái ${state.name}`}
                    onClick={() => {
                      setEditing(state);
                      setName(state.name);
                      setColor(state.color);
                      setGroup(state.group);
                      setFormError(null);
                    }}
                  >
                    Sửa
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    className="text-destructive"
                    disabled={states.length <= 1 || state.is_default}
                    title={state.is_default ? "Hãy đặt trạng thái khác làm mặc định trước khi xóa." : undefined}
                    aria-label={`Xóa trạng thái ${state.name}`}
                    onClick={() => openDelete(state)}
                  >
                    Xóa
                  </Button>
                </span>
              ) : null}
            </li>
          ))}
        </ol>

        {canEdit ? (
          <form className="flex flex-wrap items-end gap-2" onSubmit={submit} aria-label={editing ? "Sửa trạng thái" : "Thêm trạng thái"}>
            <fieldset className="flex min-w-0 flex-1 flex-wrap items-end gap-2" disabled={busy}>
              <Input
                className="min-w-40 flex-1"
                value={name}
                maxLength={50}
                placeholder="Tên trạng thái"
                aria-label="Tên trạng thái"
                onChange={(event) => {
                  setName(event.target.value);
                  setFormError(null);
                }}
              />
              <input
                type="color"
                value={color}
                aria-label="Màu trạng thái"
                className="h-9 w-10 shrink-0 cursor-pointer rounded-md border border-input bg-background p-1"
                onChange={(event) => setColor(event.target.value)}
              />
              <select className={SELECT_CLASS} aria-label="Nhóm trạng thái" value={group} onChange={(event) => setGroup(event.target.value as StateGroupDto)}>
                {STATE_GROUPS.map((value) => (
                  <option key={value} value={value}>
                    {STATE_GROUP_LABELS[value]}
                  </option>
                ))}
              </select>
            </fieldset>
            <Button type="submit" size="sm" disabled={!name.trim() || busy}>
              {editing ? "Lưu" : "Thêm"}
            </Button>
            {editing ? (
              <Button type="button" variant="outline" size="sm" onClick={reset}>
                Hủy
              </Button>
            ) : null}
          </form>
        ) : (
          <p className="text-xs text-muted-foreground">Chỉ Trưởng nhóm được thay đổi trạng thái khi dự án chưa lưu trữ.</p>
        )}
      </div>

      <Dialog open={toDelete !== null} onOpenChange={(open) => (open ? undefined : setToDelete(null))}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{`Xóa trạng thái "${toDelete?.name ?? ""}"?`}</DialogTitle>
            <DialogDescription>Các công việc đang ở trạng thái này sẽ được chuyển sang trạng thái bạn chọn.</DialogDescription>
          </DialogHeader>
          <label className="space-y-1 text-sm">
            <span className="font-medium">Chuyển công việc sang</span>
            <select className={`${SELECT_CLASS} w-full`} value={target} onChange={(event) => setTarget(event.target.value)}>
              {states
                .filter((state) => state.id !== toDelete?.id)
                .map((state) => (
                  <option key={state.id} value={state.id}>
                    {state.name}
                  </option>
                ))}
            </select>
          </label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setToDelete(null)} disabled={remove.isPending}>
              Hủy
            </Button>
            <Button type="button" variant="destructive" onClick={confirmDelete} disabled={!target || remove.isPending}>
              Xóa trạng thái
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
