import { z } from "zod";

// Nguồn: contracts/api/ai-chat-v1.yaml; không chuyển nội dung HTML thành DOM tại đây.
const uuid = z.uuid();
const version = z.number().int().min(1);
const text = z.string().trim().min(1).max(64000);
const actionId = z.string().regex(/^[a-zA-Z][a-zA-Z0-9_-]{0,63}$/);
const date = z.iso.date();
const datetime = z.iso.datetime({ offset: true });
const taskTarget = z.object({
  kind: z.literal("task").optional(),
  task_id: uuid,
  version,
});
const sprintTarget = z.object({
  kind: z.literal("sprint").optional(),
  sprint_id: uuid,
  version,
});
const projectTarget = z.object({
  kind: z.literal("project").optional(),
  project_id: uuid,
});
const localReference = z.object({ action_id: actionId });
const taskReference = z.union([taskTarget, localReference]);
const sprintReference = z.union([sprintTarget, localReference]);
const priority = z.enum(["LOW", "MEDIUM", "HIGH", "URGENT"]);
const storyPoints = z.number().int().min(0).max(2147483647).nullable();
const taskCreateFields = z.object({
  title: z.string().trim().min(1).max(300),
  description_html: z.string().max(100000).optional(),
  acceptance_criteria: z.string().max(100000).optional(),
  type: z.enum(["TASK", "BUG", "STORY", "SUBTASK"]).optional(),
  priority: priority.optional(),
  story_points: storyPoints.optional(),
  due_date: date.nullable().optional(),
  state_id: uuid.nullable().optional(),
  assignee_ids: z.array(uuid).max(100).optional(),
  parent: taskReference.nullable().optional(),
  sprint: sprintReference.nullable().optional(),
  scope_change_reason: z.string().max(4000).optional(),
});
const taskUpdateFields = z.object({
  title: z.string().trim().min(1).max(300).optional(),
  description_html: z.string().max(100000).optional(),
  acceptance_criteria: z.string().max(100000).optional(),
  priority: priority.optional(),
  story_points: storyPoints.optional(),
  due_date: date.nullable().optional(),
  state_id: uuid.optional(),
  assignee_ids: z.array(uuid).max(100).optional(),
  sprint: sprintReference.nullable().optional(),
  scope_change_reason: z.string().max(4000).optional(),
});
const sprintCreateFields = z.object({
  name: z.string().trim().min(1).max(200),
  goal: z.string().max(100000).optional(),
  start_date: date.nullable().optional(),
  end_date: date.nullable().optional(),
});
const base = {
  action_id: actionId,
  depends_on: z.array(actionId).max(100).optional(),
};
export const chatActionSchema = z.discriminatedUnion("type", [
  z.object({
    ...base,
    type: z.literal("create_task"),
    fields: taskCreateFields,
  }),
  z.object({
    ...base,
    type: z.literal("update_task"),
    target: taskTarget,
    fields: taskUpdateFields,
  }),
  z.object({
    ...base,
    type: z.literal("create_sprint"),
    fields: sprintCreateFields,
  }),
  z.object({
    ...base,
    type: z.literal("update_sprint"),
    target: sprintTarget,
    fields: sprintCreateFields.partial(),
  }),
  z.object({ ...base, type: z.literal("start_sprint"), target: sprintTarget }),
  z.object({
    ...base,
    type: z.literal("complete_sprint"),
    target: sprintTarget,
    unfinished_tasks: z.enum(["backlog", "move"]),
    target_sprint: sprintReference.nullable().optional(),
  }),
  z.object({
    ...base,
    type: z.literal("add_comment"),
    target: z.union([taskTarget, projectTarget, localReference]),
    content_html: z.string().trim().min(1).max(100000),
    mentioned_user_ids: z.array(uuid).max(100).optional(),
  }),
]);
export type ChatAction = z.infer<typeof chatActionSchema>;

export const publicChatPlanSchema = z.object({
  plan_id: uuid,
  project_id: uuid,
  version,
  digest: z.string().regex(/^[0-9a-f]{64}$/),
  actions: z.array(chatActionSchema).min(1).max(100),
  snapshots: z
    .array(
      z.object({
        action_id: actionId,
        before: z.record(z.string(), z.unknown()),
        after: z.record(z.string(), z.unknown()),
      }),
    )
    .optional(),
  source_versions: z
    .array(
      z.object({
        domain: z.enum(["project", "task", "sprint"]),
        id: uuid,
        version,
      }),
    )
    .optional(),
  parent_plan_id: uuid.nullable().optional(),
  created_at: datetime,
  expires_at: datetime,
});
export type PublicChatPlan = z.infer<typeof publicChatPlanSchema>;

const sourceSchema = z.object({
  domain: z.string().max(64),
  as_of: datetime,
  source_version: z.string().max(200).nullable().optional(),
});
const resultSchema = z.discriminatedUnion("kind", [
  z.object({
    kind: z.literal("answer"),
    message: text,
    sources: z.array(sourceSchema).max(100).optional(),
  }),
  z.object({
    kind: z.literal("clarification"),
    message: text,
    questions: z
      .array(
        z.object({
          question: text,
          options: z
            .array(
              z.object({
                value: z.string().trim().min(1).max(200),
                label: z.string().trim().min(1).max(300),
              }),
            )
            .max(100)
            .optional(),
        }),
      )
      .min(1)
      .max(10),
  }),
  z.object({
    kind: z.literal("plan"),
    message: text,
    plan: publicChatPlanSchema,
  }),
]);
// Optional metadata keeps turns from older servers readable; unknown extensions remain compatible.
const chatTurnErrorSchema = z.object({
  code: z.string().optional().catch(undefined),
  message: z.string().optional().catch(undefined),
  reason: z.string().nullable().optional().catch(undefined),
  retryable: z.boolean().nullable().optional().catch(undefined),
  request_id: z.string().nullable().optional().catch(undefined),
  status_code: z.number().int().min(400).max(599).nullable().optional().catch(undefined),
  details: z
    .union([z.record(z.string(), z.unknown()), z.array(z.unknown())])
    .nullable()
    .optional()
    .catch(undefined),
}).passthrough();
export const chatTurnResponseSchema = z.object({
  turn_id: uuid,
  session_id: uuid,
  project_id: uuid,
  status: z.enum([
    "queued",
    "running",
    "succeeded",
    "failed",
    "cancelled",
    "expired",
  ]),
  created_at: datetime,
  updated_at: datetime,
  expires_at: datetime,
  result: resultSchema.nullable().optional(),
  sources: z
    .array(
      sourceSchema.extend({
        status: z.string(),
        warning: z.string().nullable().optional(),
      }),
    )
    .optional(),
  error: chatTurnErrorSchema.nullable().optional(),
});
export type ChatTurnResponse = z.infer<typeof chatTurnResponseSchema>;
export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
}
export interface InitialChatTarget {
  type: "task" | "sprint";
  id: string;
}
export interface ChatTurnInput {
  project_id: string;
  session_id: string;
  message: string;
  history?: ChatHistoryMessage[];
  initial_target?: InitialChatTarget | null;
}

export const appliedActionResultSchema = z.object({
  action_id: z.string(),
  type: z.enum([
    "create_task",
    "update_task",
    "create_sprint",
    "update_sprint",
    "start_sprint",
    "complete_sprint",
    "add_comment",
  ]),
  resource_type: z.enum(["task", "sprint", "comment"]),
  resource_id: z.uuid(),
  version: z.number().int().nullable().optional(),
  task_code: z.string().nullable().optional(),
  title: z.string().nullable().optional(),
});
export type AppliedActionResult = z.infer<typeof appliedActionResultSchema>;

export const applyChatPlanResultSchema = z.object({
  plan_id: z.uuid(),
  project_id: z.uuid(),
  version: z.number().int().min(1),
  digest: z.string().regex(/^[0-9a-f]{64}$/),
  applied_at: z.string(),
  board_revision: z.number().int().min(0),
  applied_count: z.number().int().min(0),
  results: z.array(appliedActionResultSchema),
});
export type ApplyChatPlanResult = z.infer<typeof applyChatPlanResultSchema>;

export interface ApplyChatPlanInput {
  plan_id: string;
  version: number;
  digest: string;
}
