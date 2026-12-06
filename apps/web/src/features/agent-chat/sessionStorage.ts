import { z } from "zod";

import { applyChatPlanResultSchema } from "@/lib/api/chat/dto";
import type { ChatEntry } from "./types";

const PREFIX = "utask.agent-chat.";
const MAX_ENTRY_TEXT_CHARACTERS = 64000;
const MAX_HISTORY_MESSAGES = 200;
const MAX_STORED_ENTRIES = 200;
const MAX_STORAGE_CHARACTERS = 1_000_000;
const entrySchema = z.object({
  id: z.string().max(100),
  role: z.enum(["user", "assistant"]),
  text: z.string().max(MAX_ENTRY_TEXT_CHARACTERS),
  error: z.boolean().optional(),
  planId: z.uuid().optional(),
  applied: applyChatPlanResultSchema.optional(),
  questions: z
    .array(
      z.object({
        question: z.string().max(MAX_ENTRY_TEXT_CHARACTERS),
        options: z
          .array(
            z.object({
              value: z.string().max(200),
              label: z.string().max(300),
            }),
          )
          .max(100)
          .optional(),
      }),
    )
    .min(1)
    .max(10)
    .optional(),
  sources: z
    .array(
      z.object({
        domain: z.string().max(64),
        as_of: z.iso.datetime({ offset: true }),
        source_version: z.string().max(200).nullable().optional(),
        status: z.string().max(64),
        warning: z.string().nullable().optional(),
      }),
    )
    .max(100)
    .optional(),
});
const targetSchema = z.object({
  type: z.enum(["task", "sprint"]),
  id: z.uuid(),
  label: z.string().max(300),
});
const pendingSchema = z.object({
  key: z.string().max(256),
  input: z.object({
    project_id: z.uuid(),
    session_id: z.uuid(),
    message: z.string().max(MAX_ENTRY_TEXT_CHARACTERS),
    history: z
      .array(
        z.object({
          role: z.enum(["user", "assistant"]),
          content: z.string().max(MAX_ENTRY_TEXT_CHARACTERS),
        }),
      )
      .max(MAX_HISTORY_MESSAGES),
    initial_target: z
      .object({ type: z.enum(["task", "sprint"]), id: z.uuid() })
      .optional(),
  }),
});
const pendingApplySchema = z.object({
  entryId: z.string().max(100),
  planId: z.uuid(),
  version: z.number().int().min(1),
  digest: z.string().regex(/^[0-9a-f]{64}$/),
  idempotencyKey: z.uuid(),
});
const savedSchema = z.object({
  version: z.literal(1),
  userId: z.string().max(100),
  projectId: z.string().max(100),
  sessionId: z.uuid(),
  open: z.boolean(),
  draft: z.string().max(MAX_ENTRY_TEXT_CHARACTERS),
  entries: z.array(entrySchema).max(MAX_STORED_ENTRIES),
  target: targetSchema.nullable(),
  activeTurnId: z.uuid().nullable(),
  pending: pendingSchema.nullable(),
  pendingApply: pendingApplySchema.nullable().optional(),
});
export type SavedChat = z.infer<typeof savedSchema>;
export type PendingSubmission = z.infer<typeof pendingSchema>;
export type PendingPlanApply = z.infer<typeof pendingApplySchema>;

function storageKey(userId: string, projectId: string) {
  return (
    PREFIX + encodeURIComponent(userId) + "." + encodeURIComponent(projectId)
  );
}

export function readChat(userId: string, projectId: string): SavedChat | null {
  try {
    const key = storageKey(userId, projectId);
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;
    if (raw.length > MAX_STORAGE_CHARACTERS) {
      sessionStorage.removeItem(key);
      return null;
    }
    const parsed = savedSchema.safeParse(JSON.parse(raw));
    if (
      !parsed.success ||
      parsed.data.userId !== userId ||
      parsed.data.projectId !== projectId ||
      (parsed.data.pending &&
        (parsed.data.pending.input.project_id !== projectId ||
          parsed.data.pending.input.session_id !== parsed.data.sessionId))
    ) {
      sessionStorage.removeItem(key);
      return null;
    }
    return parsed.data;
  } catch {
    return null;
  }
}

export function writeChat(value: SavedChat) {
  try {
    const compact = { ...value, entries: [...value.entries] };
    let serialized = JSON.stringify(compact);
    while (serialized.length > MAX_STORAGE_CHARACTERS && compact.entries.length) {
      compact.entries.shift();
      serialized = JSON.stringify(compact);
    }
    if (serialized.length > MAX_STORAGE_CHARACTERS) {
      compact.draft = "";
      serialized = JSON.stringify(compact);
    }
    if (serialized.length > MAX_STORAGE_CHARACTERS) return false;
    sessionStorage.setItem(
      storageKey(value.userId, value.projectId),
      serialized,
    );
    return true;
  } catch {
    return false;
  }
}

export function clearChat(userId: string, projectId: string) {
  try {
    sessionStorage.removeItem(storageKey(userId, projectId));
  } catch {
    /* Storage may be unavailable. */
  }
}

/** Only keys owned by chat; never touches login, business drafts or other apps. */
export function clearOtherChats(userId: string, projectId: string) {
  try {
    const keep = storageKey(userId, projectId);
    const keys = Array.from({ length: sessionStorage.length }, (_, i) =>
      sessionStorage.key(i),
    );
    for (const key of keys)
      if (key?.startsWith(PREFIX) && key !== keep)
        sessionStorage.removeItem(key);
  } catch {
    /* In-memory chat continues without persistence. */
  }
}

export function clearAllChats() {
  try {
    const keys = Array.from({ length: sessionStorage.length }, (_, i) =>
      sessionStorage.key(i),
    );
    for (const key of keys)
      if (key?.startsWith(PREFIX)) sessionStorage.removeItem(key);
  } catch {
    /* Storage may be unavailable. */
  }
}

export function storedEntries(
  entries: readonly ChatEntry[],
): SavedChat["entries"] {
  return entries
    .slice(-MAX_STORED_ENTRIES)
    .map(
      ({ id, role, text, error, result, restoringPlanId, sources, applied }) => ({
        id,
        role,
        text,
        ...(error ? { error: true } : {}),
        ...(sources?.length ? { sources } : {}),
        ...(applied ? { applied } : {}),
        ...(result?.kind === "clarification"
          ? { questions: result.questions }
          : {}),
        ...(result?.kind === "plan"
          ? { planId: result.plan.plan_id }
          : restoringPlanId
            ? { planId: restoringPlanId }
            : {}),
      }),
    );
}
