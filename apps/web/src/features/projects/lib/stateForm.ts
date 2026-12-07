import type { StateDto, StateGroupDto } from "@/lib/api/work/dto";

export const STATE_NAME_MAX = 50;

export const STATE_GROUP_LABELS: Record<StateGroupDto, string> = {
  BACKLOG: "Backlog",
  UNSTARTED: "Chưa bắt đầu",
  STARTED: "Đang làm",
  REVIEW: "Đang xem xét",
  COMPLETED: "Hoàn thành",
  CANCELLED: "Đã hủy",
};

export const STATE_GROUPS = Object.keys(STATE_GROUP_LABELS) as StateGroupDto[];

/** Thông báo lỗi của form trạng thái, hoặc `null` khi hợp lệ. */
export function validateStateForm(values: { name: string; color: string }): string | null {
  const name = values.name.trim();
  if (!name) return "Tên trạng thái không được để trống.";
  if (name.length > STATE_NAME_MAX) return `Tên trạng thái không được vượt quá ${STATE_NAME_MAX} ký tự.`;
  if (!/^#[0-9A-Fa-f]{6}$/.test(values.color)) return "Màu trạng thái phải có dạng #RRGGBB.";
  return null;
}

/** Trạng thái mới nằm cuối Board. */
export function nextSequence(states: readonly StateDto[]): number {
  return states.reduce((max, state) => Math.max(max, state.sequence), 0) + 1;
}

/**
 * `sequence` để đưa `state` lên (`-1`) hoặc xuống (`+1`) một vị trí: nằm giữa hai láng giềng mới,
 * nên chỉ cần một lệnh sửa. `null` khi đã ở đầu/cuối.
 */
export function sequenceForMove(states: readonly StateDto[], stateId: string, direction: -1 | 1): number | null {
  const ordered = [...states].sort((a, b) => a.sequence - b.sequence);
  const index = ordered.findIndex((state) => state.id === stateId);
  const neighbour = ordered[index + direction];
  if (index < 0 || !neighbour) return null;
  const beyond = ordered[index + direction * 2];
  if (direction === -1) return beyond ? (beyond.sequence + neighbour.sequence) / 2 : neighbour.sequence - 1;
  return beyond ? (neighbour.sequence + beyond.sequence) / 2 : neighbour.sequence + 1;
}
