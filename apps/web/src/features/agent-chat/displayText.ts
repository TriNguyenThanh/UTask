import type { ChatVisualization } from "@/lib/api/chat/dto";
import type { ChatEntityLabels } from "./types";

export const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const SHORT_ENTITY_ID_RE =
  /^(?:Trạng thái|Chu kỳ|Công việc|Thành viên)\s+#[0-9a-f]{6,12}$/i;

const UUID_GLOBAL_RE =
  /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi;
const PAREN_UUID_RE =
  /[ \t]*\(\s*(?:(?:id|user_id|task_id|sprint_id|project_id|state_id)\s*[:=]\s*)?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s*\)/gi;
const TAGGED_UUID_RE =
  /\b(?:user_id|task_id|sprint_id|project_id|state_id|id)\s*[:=]\s*([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b/gi;
const LEAKED_SHORT_ENTITY_RE =
  /\b(Trạng thái|Chu kỳ|Công việc|Thành viên)\s+#([0-9a-f]{6,12})\b/gi;

export const ENTITY_UNKNOWN_LABELS: Record<keyof ChatEntityLabels, string> = {
  states: "Trạng thái đã chọn",
  sprints: "Chu kỳ đã chọn",
  tasks: "Công việc đã chọn",
  members: "Thành viên đã chọn",
};

const PREFIX_DOMAIN_MAP: Readonly<Record<string, keyof ChatEntityLabels>> = {
  "trạng thái": "states",
  "chu kỳ": "sprints",
  "công việc": "tasks",
  "thành viên": "members",
};

function buildLabelIndex(entityLabels: ChatEntityLabels) {
  const byId = new Map<string, string>();
  const prefixCounts = new Map<string, number>();
  const entries: Array<[string, string]> = [];

  for (const map of [
    entityLabels.states,
    entityLabels.sprints,
    entityLabels.tasks,
    entityLabels.members,
  ]) {
    for (const [id, label] of Object.entries(map)) {
      const normalizedId = id.trim().toLowerCase();
      const cleanLabel = label.trim();
      if (!normalizedId || !cleanLabel || UUID_RE.test(cleanLabel)) continue;
      byId.set(normalizedId, cleanLabel);
      entries.push([normalizedId, cleanLabel]);
      if (UUID_RE.test(normalizedId)) {
        const prefix8 = normalizedId.slice(0, 8);
        prefixCounts.set(prefix8, (prefixCounts.get(prefix8) ?? 0) + 1);
      }
    }
  }

  const uniquePrefixes = new Map<string, string>();
  for (const [id, label] of entries) {
    if (UUID_RE.test(id)) {
      const prefix8 = id.slice(0, 8);
      if (prefixCounts.get(prefix8) === 1) {
        uniquePrefixes.set(prefix8, label);
      }
    }
  }

  return { byId, uniquePrefixes };
}

export function lookupAnyEntityLabel(
  id: string,
  entityLabels: ChatEntityLabels,
): string | undefined {
  const trimmed = id.trim();
  if (!trimmed) return undefined;
  const direct =
    entityLabels.states[trimmed] ??
    entityLabels.sprints[trimmed] ??
    entityLabels.tasks[trimmed] ??
    entityLabels.members[trimmed];
  if (direct && !UUID_RE.test(direct.trim())) return direct.trim();

  const lower = trimmed.toLowerCase();
  const { byId } = buildLabelIndex(entityLabels);
  return byId.get(lower);
}

export function resolveEntityLabel(
  domain: keyof ChatEntityLabels,
  id: string,
  entityLabels: ChatEntityLabels,
): string {
  const trimmed = id.trim();
  const direct = entityLabels[domain][trimmed];
  if (direct && !UUID_RE.test(direct.trim())) return direct.trim();

  const lower = trimmed.toLowerCase();
  for (const [key, value] of Object.entries(entityLabels[domain])) {
    if (key.trim().toLowerCase() === lower && !UUID_RE.test(value.trim())) {
      return value.trim();
    }
  }

  if (UUID_RE.test(trimmed) || SHORT_ENTITY_ID_RE.test(trimmed)) {
    return ENTITY_UNKNOWN_LABELS[domain];
  }
  return trimmed;
}

export function sanitizeAgentText(
  text: string,
  entityLabels: ChatEntityLabels,
  fallback = "Thông tin liên quan",
): string {
  if (!text) return fallback;
  const { byId, uniquePrefixes } = buildLabelIndex(entityLabels);

  let cleaned = text.replace(
    PAREN_UUID_RE,
    (_full, rawId: string, offset: number, source: string) => {
      const id = rawId.toLowerCase();
      const label = byId.get(id);
      const preceding = source.slice(0, offset).trimEnd().toLowerCase();
      if (label) {
        const base = label.split(" (")[0]?.toLowerCase() ?? "";
        if (preceding.endsWith(label.toLowerCase())) {
          return "";
        }
        if (base && preceding.endsWith(base)) {
          const parenIndex = label.indexOf(" (");
          return parenIndex >= 0 ? label.slice(parenIndex) : "";
        }
        return `${preceding ? " " : ""}(${label})`;
      }
      return preceding ? "" : "(đối tượng liên quan)";
    },
  );

  cleaned = cleaned.replace(
    TAGGED_UUID_RE,
    (_full, rawId: string) => byId.get(rawId.toLowerCase()) ?? "đối tượng liên quan",
  );

  cleaned = cleaned.replace(
    UUID_GLOBAL_RE,
    (rawId: string) => byId.get(rawId.toLowerCase()) ?? "đối tượng liên quan",
  );

  cleaned = cleaned.replace(
    LEAKED_SHORT_ENTITY_RE,
    (_full, prefix: string, hex: string) => {
      const label = uniquePrefixes.get(hex.toLowerCase().slice(0, 8));
      if (label) return label;
      const domain = PREFIX_DOMAIN_MAP[prefix.toLowerCase()];
      return domain ? ENTITY_UNKNOWN_LABELS[domain] : "đối tượng liên quan";
    },
  );

  if (uniquePrefixes.size > 0) {
    cleaned = cleaned.replace(
      /#([0-9a-f]{8})\b/gi,
      (full, hex: string) => uniquePrefixes.get(hex.toLowerCase()) ?? full,
    );
  }

  const normalized = cleaned
    .split("\n")
    .map((line) => line.replace(/(\S) {2,}/g, "$1 ").trimEnd())
    .join("\n")
    .trim();

  return normalized || fallback;
}

export function sanitizeVisualizations(
  visualizations: readonly ChatVisualization[],
  entityLabels: ChatEntityLabels,
): ChatVisualization[] {
  return visualizations.map((viz) => {
    if (viz.type === "kpi_grid") {
      return {
        ...viz,
        title: sanitizeAgentText(viz.title, entityLabels, "Thống kê"),
        subtitle:
          viz.subtitle != null
            ? sanitizeAgentText(viz.subtitle, entityLabels, "") || null
            : viz.subtitle,
        items: viz.items.map((item) => ({
          ...item,
          label: sanitizeAgentText(item.label, entityLabels, "Chỉ số"),
          unit: item.unit ? sanitizeAgentText(item.unit, entityLabels, "") : item.unit,
          context_text:
            item.context_text != null
              ? sanitizeAgentText(item.context_text, entityLabels, "") || null
              : item.context_text,
        })),
      };
    }
    if (viz.type === "chart") {
      return {
        ...viz,
        title: sanitizeAgentText(viz.title, entityLabels, "Biểu đồ"),
        subtitle:
          viz.subtitle != null
            ? sanitizeAgentText(viz.subtitle, entityLabels, "") || null
            : viz.subtitle,
        unit: viz.unit ? sanitizeAgentText(viz.unit, entityLabels, "") : viz.unit,
        categories: viz.categories.map((category, index) =>
          sanitizeAgentText(category, entityLabels, `Mục ${index + 1}`),
        ),
        series: viz.series.map((series, index) => ({
          ...series,
          name: sanitizeAgentText(series.name, entityLabels, `Chuỗi ${index + 1}`),
        })),
      };
    }
    return {
      ...viz,
      title: sanitizeAgentText(viz.title, entityLabels, "Bảng dữ liệu"),
      subtitle:
        viz.subtitle != null
          ? sanitizeAgentText(viz.subtitle, entityLabels, "") || null
          : viz.subtitle,
      columns: viz.columns.map((col) => ({
        ...col,
        label: sanitizeAgentText(col.label, entityLabels, col.key),
      })),
      rows: viz.rows.map((row) =>
        Object.fromEntries(
          Object.entries(row).map(([key, value]) => [
            key,
            typeof value === "string"
              ? sanitizeAgentText(value, entityLabels, "-")
              : value,
          ]),
        ),
      ),
    };
  });
}
