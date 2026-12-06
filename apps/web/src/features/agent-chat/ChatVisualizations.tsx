import { useState } from "react";
import { BarChart3, Maximize2, Minimize2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import type {
  ChartVisualization,
  ChatVisualization,
  KpiGridVisualization,
  TableVisualization,
} from "@/lib/api/chat/dto";

const NUMBER_FORMATTER = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 2,
});

const SERIES_COLORS = {
  primary: "#5645d4",
  success: "#0d9488",
  warning: "#d97706",
  danger: "#b42318",
  info: "#2563eb",
  muted: "#666766",
} as const;

const DONUT_SEGMENT_COLORS = [
  "#5645d4",
  "#0d9488",
  "#d97706",
  "#2563eb",
  "#b42318",
  "#666766",
  "#7c3aed",
  "#059669",
] as const;

const KPI_TONE_CLASSES = {
  neutral: "border-border bg-muted/35",
  primary: "border-l-2 border-l-[#5645d4] bg-[#eeecfa]/50",
  success: "border-l-2 border-l-emerald-600 bg-emerald-500/10",
  warning: "border-l-2 border-l-amber-600 bg-amber-500/10",
  danger: "border-l-2 border-l-[#b42318] bg-red-500/10",
} as const;

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return NUMBER_FORMATTER.format(value);
}

function formatMetricValue(
  value: number | null | undefined,
  unit: string | undefined,
): string {
  const formatted = formatNumber(value);
  if (formatted === "—" || !unit) {
    return formatted;
  }
  return unit === "%" ? `${formatted}%` : `${formatted} ${unit}`;
}

function truncateLabel(text: string, maxLength: number): string {
  const chars = Array.from(text);
  if (chars.length <= maxLength) {
    return text;
  }
  return chars.slice(0, Math.max(1, maxLength - 1)).join("") + "…";
}

function niceAxisMax(rawMax: number): number {
  if (!Number.isFinite(rawMax) || rawMax <= 0) {
    return 1;
  }
  if (rawMax <= 5) {
    return Math.ceil(rawMax);
  }
  const magnitude = 10 ** Math.floor(Math.log10(rawMax));
  const normalized = rawMax / magnitude;
  const step =
    normalized <= 1.2
      ? 1.2
      : normalized <= 1.5
        ? 1.5
        : normalized <= 2
          ? 2
          : normalized <= 2.5
            ? 2.5
            : normalized <= 5
              ? 5
              : 10;
  return step * magnitude;
}

function seriesColor(
  tone: keyof typeof SERIES_COLORS | undefined,
  index: number,
): string {
  if (tone && tone in SERIES_COLORS) {
    return SERIES_COLORS[tone];
  }
  return DONUT_SEGMENT_COLORS[index % DONUT_SEGMENT_COLORS.length];
}

function WidgetFrame({
  title,
  subtitle,
  meta,
  wide,
  children,
}: Readonly<{
  title: string;
  subtitle?: string | null;
  meta?: string;
  wide?: boolean;
  children: React.ReactNode;
}>) {
  return (
    <section
      aria-label={title}
      className={`grid gap-2 rounded-lg border bg-[#fcfcfb] p-3 text-xs text-foreground ${
        wide ? "@lg:col-span-2" : ""
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-1.5">
        <div className="min-w-0">
          <h4 className="font-semibold leading-snug">{title}</h4>
          {subtitle ? (
            <p className="mt-0.5 text-[0.7rem] text-muted-foreground">
              {subtitle}
            </p>
          ) : null}
        </div>
        {meta ? (
          <span className="shrink-0 rounded-full border bg-background px-2 py-0.5 text-[0.68rem] text-muted-foreground">
            {meta}
          </span>
        ) : null}
      </div>
      {children}
    </section>
  );
}

function KpiGridWidget({
  visualization,
}: Readonly<{ visualization: KpiGridVisualization }>) {
  return (
    <WidgetFrame
      title={visualization.title}
      subtitle={visualization.subtitle}
      wide
    >
      <dl className="grid grid-cols-2 gap-2 @md:grid-cols-3 @xl:grid-cols-4">
        {visualization.items.map((item, index) => {
          const toneClass = KPI_TONE_CLASSES[item.tone ?? "neutral"];
          return (
            <div
              key={`${item.label}-${index}`}
              className={`rounded-md border px-2.5 py-2 ${toneClass}`}
            >
              <dt className="text-[0.7rem] text-muted-foreground">
                {item.label}
              </dt>
              <dd className="mt-0.5 text-base font-semibold tabular-nums">
                {formatMetricValue(item.value, item.unit)}
              </dd>
              {item.context_text ? (
                <p className="mt-0.5 text-[0.68rem] text-muted-foreground">
                  {item.context_text}
                </p>
              ) : null}
            </div>
          );
        })}
      </dl>
    </WidgetFrame>
  );
}

function SeriesLegend({
  series,
}: Readonly<{ series: ChartVisualization["series"] }>) {
  if (series.length <= 1) {
    return null;
  }
  return (
    <ul className="flex flex-wrap gap-2 text-[0.7rem] text-muted-foreground">
      {series.map((item, index) => (
        <li key={`${item.name}-${index}`} className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block size-2.5 rounded-xs"
            style={{ backgroundColor: seriesColor(item.tone, index) }}
          />
          <span>{item.name}</span>
        </li>
      ))}
    </ul>
  );
}

function HorizontalBarChart({
  visualization,
}: Readonly<{ visualization: ChartVisualization }>) {
  const maxVal = Math.max(
    1,
    ...visualization.series.flatMap((series) => series.values),
  );
  const singleSeries = visualization.series.length === 1;
  return (
    <WidgetFrame
      title={visualization.title}
      subtitle={visualization.subtitle}
      meta={visualization.unit || undefined}
    >
      <SeriesLegend series={visualization.series} />
      <ul
        aria-label={visualization.title}
        className="grid gap-2"
      >
        {visualization.categories.map((category, categoryIndex) => (
          <li key={`${category}-${categoryIndex}`} className="grid gap-1">
            {singleSeries ? (
              <>
                <div className="flex items-baseline justify-between gap-2 text-[0.75rem]">
                  <span className="min-w-0 break-words font-medium">
                    {category}
                  </span>
                  <span className="shrink-0 font-medium tabular-nums text-muted-foreground">
                    {formatMetricValue(
                      visualization.series[0].values[categoryIndex],
                      visualization.unit,
                    )}
                  </span>
                </div>
                <svg
                  viewBox="0 0 100 8"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                  className="h-2 w-full overflow-hidden rounded-full bg-muted"
                >
                  <rect
                    x={0}
                    y={0}
                    width={Number(
                      (
                        (visualization.series[0].values[categoryIndex] /
                          maxVal) *
                        100
                      ).toFixed(2),
                    )}
                    height={8}
                    rx={4}
                    fill={seriesColor(visualization.series[0].tone, 0)}
                  />
                </svg>
              </>
            ) : (
              <>
                <span className="text-[0.75rem] font-medium">{category}</span>
                <div className="grid gap-1">
                  {visualization.series.map((series, seriesIndex) => {
                    const value = series.values[categoryIndex];
                    return (
                      <div
                        key={`${series.name}-${seriesIndex}`}
                        className="grid grid-cols-[1fr_auto] items-center gap-2"
                      >
                        <svg
                          viewBox="0 0 100 7"
                          preserveAspectRatio="none"
                          aria-hidden="true"
                          className="h-1.5 w-full overflow-hidden rounded-full bg-muted"
                        >
                          <rect
                            x={0}
                            y={0}
                            width={Number(
                              ((value / maxVal) * 100).toFixed(2),
                            )}
                            height={7}
                            rx={3.5}
                            fill={seriesColor(series.tone, seriesIndex)}
                          />
                        </svg>
                        <span className="text-[0.7rem] tabular-nums text-muted-foreground">
                          {formatMetricValue(value, visualization.unit)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
    </WidgetFrame>
  );
}

function VerticalBarChart({
  visualization,
}: Readonly<{ visualization: ChartVisualization }>) {
  const [previewIndex, setPreviewIndex] = useState<number | null>(null);
  const [pinnedIndex, setPinnedIndex] = useState<number | null>(null);
  const activeIndex = previewIndex ?? pinnedIndex;
  const stacked = visualization.chart_kind === "stacked_bar";
  const categoryTotals = visualization.categories.map((_, index) =>
    visualization.series.reduce((sum, item) => sum + item.values[index], 0),
  );
  const rawMax = stacked
    ? Math.max(0, ...categoryTotals)
    : Math.max(0, ...visualization.series.flatMap((series) => series.values));
  const scaleMax = niceAxisMax(rawMax);
  const viewWidth = 360;
  const viewHeight = 188;
  const marginLeft = 36;
  const marginRight = 10;
  const marginTop = 14;
  const marginBottom = 34;
  const plotWidth = viewWidth - marginLeft - marginRight;
  const plotHeight = viewHeight - marginTop - marginBottom;
  const categoryCount = visualization.categories.length;
  const slotWidth = plotWidth / categoryCount;
  const showBarValues =
    !stacked && visualization.series.length === 1 && categoryCount <= 8;
  const maxLabelChars = categoryCount <= 4 ? 14 : categoryCount <= 7 ? 10 : 7;
  const activeCategory =
    activeIndex !== null ? visualization.categories[activeIndex] : null;

  return (
    <WidgetFrame
      title={visualization.title}
      subtitle={visualization.subtitle}
      meta={visualization.unit || undefined}
    >
      <SeriesLegend series={visualization.series} />
      <svg
        viewBox={`0 0 ${viewWidth} ${viewHeight}`}
        role="img"
        aria-label={visualization.title}
        className="w-full select-none overflow-visible"
      >
        {[0, 0.5, 1].map((ratio) => {
          const y = Number((marginTop + plotHeight * (1 - ratio)).toFixed(2));
          const tickValue = Number((scaleMax * ratio).toFixed(2));
          return (
            <g key={ratio}>
              <line
                x1={marginLeft}
                y1={y}
                x2={viewWidth - marginRight}
                y2={y}
                stroke="#e5e3df"
                strokeDasharray={ratio === 0 ? undefined : "3 3"}
              />
              <text
                x={marginLeft - 5}
                y={y + 3}
                textAnchor="end"
                className="fill-[#666766] text-[9px] tabular-nums"
              >
                {formatNumber(tickValue)}
              </text>
            </g>
          );
        })}

        {visualization.categories.map((category, index) => {
          const slotStart = marginLeft + index * slotWidth;
          const groupWidth = Math.min(44, slotWidth * 0.72);
          const groupStart = slotStart + (slotWidth - groupWidth) / 2;
          const isActive = activeIndex === index;
          const summaryText = visualization.series
            .map(
              (series) =>
                `${series.name}: ${formatMetricValue(series.values[index], visualization.unit)}`,
            )
            .join(", ");

          let stackedOffset = 0;

          return (
            <g
              key={`${category}-${index}`}
              tabIndex={0}
              role="button"
              aria-label={`${category} (${summaryText})`}
              className="cursor-pointer outline-none"
              onMouseEnter={() => setPreviewIndex(index)}
              onMouseLeave={() => setPreviewIndex(null)}
              onFocus={() => setPreviewIndex(index)}
              onBlur={() => setPreviewIndex(null)}
              onClick={() =>
                setPinnedIndex((current) => (current === index ? null : index))
              }
            >
              <title>{`${category}: ${summaryText}`}</title>
              <rect
                x={Number(slotStart.toFixed(2))}
                y={marginTop}
                width={Number(slotWidth.toFixed(2))}
                height={plotHeight}
                rx={4}
                fill={isActive ? "#eeecfa" : "transparent"}
                opacity={isActive ? 0.55 : 0}
              />
              {stacked
                ? visualization.series.map((series, seriesIndex) => {
                    const value = series.values[index];
                    const height = (value / scaleMax) * plotHeight;
                    stackedOffset += height;
                    const y = marginTop + plotHeight - stackedOffset;
                    return (
                      <rect
                        key={`${series.name}-${seriesIndex}`}
                        x={Number(groupStart.toFixed(2))}
                        y={Number(y.toFixed(2))}
                        width={Number(groupWidth.toFixed(2))}
                        height={Number(Math.max(0, height).toFixed(2))}
                        rx={seriesIndex === visualization.series.length - 1 ? 3 : 0}
                        fill={seriesColor(series.tone, seriesIndex)}
                      />
                    );
                  })
                : visualization.series.map((series, seriesIndex) => {
                    const value = series.values[index];
                    const gap = visualization.series.length > 1 ? 2 : 0;
                    const barWidth = Math.max(
                      4,
                      (groupWidth - gap * (visualization.series.length - 1)) /
                        visualization.series.length,
                    );
                    const x = groupStart + seriesIndex * (barWidth + gap);
                    const height = (value / scaleMax) * plotHeight;
                    const y = marginTop + plotHeight - height;
                    return (
                      <g key={`${series.name}-${seriesIndex}`}>
                        <rect
                          x={Number(x.toFixed(2))}
                          y={Number(y.toFixed(2))}
                          width={Number(barWidth.toFixed(2))}
                          height={Number(Math.max(0, height).toFixed(2))}
                          rx={3}
                          fill={seriesColor(series.tone, seriesIndex)}
                        />
                        {showBarValues ? (
                          <text
                            x={Number((x + barWidth / 2).toFixed(2))}
                            y={Number(Math.max(marginTop - 2, y - 4).toFixed(2))}
                            textAnchor="middle"
                            className="fill-[#1a1c1c] text-[9px] font-medium tabular-nums"
                          >
                            {formatNumber(value)}
                          </text>
                        ) : null}
                      </g>
                    );
                  })}
              <text
                x={Number((slotStart + slotWidth / 2).toFixed(2))}
                y={viewHeight - 14}
                textAnchor="middle"
                className={`text-[9.5px] ${
                  isActive ? "fill-[#5645d4] font-semibold" : "fill-[#666766]"
                }`}
              >
                {truncateLabel(category, maxLabelChars)}
              </text>
            </g>
          );
        })}
      </svg>
      {activeCategory !== null && activeIndex !== null ? (
        <div
          aria-live="polite"
          className="flex flex-wrap items-center justify-between gap-2 rounded bg-muted/60 px-2.5 py-1.5 text-[0.72rem]"
        >
          <span className="font-medium">{activeCategory}</span>
          <span className="tabular-nums text-muted-foreground">
            {visualization.series
              .map(
                (series) =>
                  `${series.name}: ${formatMetricValue(
                    series.values[activeIndex],
                    visualization.unit,
                  )}`,
              )
              .join(" · ")}
          </span>
        </div>
      ) : null}
    </WidgetFrame>
  );
}

function DonutChart({
  visualization,
}: Readonly<{ visualization: ChartVisualization }>) {
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const values = visualization.series[0]?.values ?? [];
  const total = values.reduce((sum, value) => sum + value, 0);

  if (total <= 0) {
    return (
      <WidgetFrame
        title={visualization.title}
        subtitle={visualization.subtitle}
      >
        <p className="text-[0.74rem] text-muted-foreground">
          Chưa có số liệu dương để hiển thị biểu đồ.
        </p>
      </WidgetFrame>
    );
  }

  const radius = 48;
  const circumference = 2 * Math.PI * radius;
  let runningOffset = 0;
  const segments = visualization.categories.map((label, index) => {
    const value = values[index] ?? 0;
    const share = value / total;
    const arc = share * circumference;
    const offset = runningOffset;
    runningOffset += arc;
    return {
      index,
      label,
      value,
      percent: Math.round(share * 100),
      arc,
      offset,
      color: DONUT_SEGMENT_COLORS[index % DONUT_SEGMENT_COLORS.length],
    };
  });

  const activeSegment =
    activeIndex !== null ? segments[activeIndex] ?? null : null;

  return (
    <WidgetFrame
      title={visualization.title}
      subtitle={visualization.subtitle}
      meta={visualization.unit || undefined}
    >
      <div className="grid items-center gap-3 @sm:grid-cols-[136px_1fr]">
        <svg
          viewBox="0 0 140 140"
          role="img"
          aria-label={visualization.title}
          className="mx-auto size-32 shrink-0"
        >
          <circle
            cx={70}
            cy={70}
            r={radius}
            fill="none"
            stroke="#f4f3f2"
            strokeWidth={22}
          />
          <g transform="rotate(-90 70 70)">
            {segments.map((segment) =>
              segment.arc > 0 ? (
                <circle
                  key={`${segment.label}-${segment.index}`}
                  cx={70}
                  cy={70}
                  r={radius}
                  fill="none"
                  stroke={segment.color}
                  strokeWidth={activeIndex === segment.index ? 25 : 22}
                  strokeDasharray={`${segment.arc.toFixed(2)} ${(
                    circumference - segment.arc
                  ).toFixed(2)}`}
                  strokeDashoffset={(-segment.offset).toFixed(2)}
                  className="cursor-pointer transition-[stroke-width] duration-150"
                  onMouseEnter={() => setActiveIndex(segment.index)}
                  onMouseLeave={() => setActiveIndex(null)}
                >
                  <title>
                    {`${segment.label}: ${formatMetricValue(segment.value, visualization.unit)} (${segment.percent}%)`}
                  </title>
                </circle>
              ) : null,
            )}
          </g>
          <text
            x={70}
            y={68}
            textAnchor="middle"
            className="fill-[#1a1c1c] text-[15px] font-bold tabular-nums"
          >
            {activeSegment
              ? `${activeSegment.percent}%`
              : formatNumber(total)}
          </text>
          <text
            x={70}
            y={84}
            textAnchor="middle"
            className="fill-[#666766] text-[9.5px]"
          >
            {activeSegment
              ? truncateLabel(activeSegment.label, 12)
              : visualization.unit || "Tổng"}
          </text>
        </svg>

        <ul className="grid gap-1">
          {segments.map((segment) => (
            <li key={`${segment.label}-${segment.index}`}>
              <button
                type="button"
                className={`flex w-full items-center justify-between gap-2 rounded px-1.5 py-1 text-left text-[0.74rem] transition-colors ${
                  activeIndex === segment.index
                    ? "bg-[#eeecfa]/70"
                    : "hover:bg-muted/60"
                }`}
                onMouseEnter={() => setActiveIndex(segment.index)}
                onMouseLeave={() => setActiveIndex(null)}
                onFocus={() => setActiveIndex(segment.index)}
                onBlur={() => setActiveIndex(null)}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="size-2.5 shrink-0 rounded-full"
                    style={{ backgroundColor: segment.color }}
                  />
                  <span className="truncate">{segment.label}</span>
                </span>
                <span className="shrink-0 tabular-nums text-muted-foreground">
                  {formatMetricValue(segment.value, visualization.unit)} (
                  {segment.percent}%)
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </WidgetFrame>
  );
}

function DataTableWidget({
  visualization,
}: Readonly<{ visualization: TableVisualization }>) {
  return (
    <WidgetFrame
      title={visualization.title}
      subtitle={visualization.subtitle}
      wide={visualization.columns.length >= 4}
    >
      <div className="overflow-x-auto rounded-md border bg-background">
        <table className="w-full text-[0.75rem]" aria-label={visualization.title}>
          <thead className="bg-muted/40">
            <tr>
              {visualization.columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  className={`px-2.5 py-1.5 font-medium ${
                    column.align === "right" ? "text-right" : "text-left"
                  }`}
                >
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y">
            {visualization.rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {visualization.columns.map((column) => {
                  const raw = row[column.key];
                  const cellText =
                    typeof raw === "number"
                      ? formatNumber(raw)
                      : raw === null || raw === undefined || raw === ""
                        ? "—"
                        : raw;
                  return (
                    <td
                      key={column.key}
                      className={`px-2.5 py-1.5 ${
                        column.align === "right"
                          ? "text-right tabular-nums"
                          : "text-left"
                      }`}
                    >
                      {cellText}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </WidgetFrame>
  );
}

function VisualizationItem({
  visualization,
}: Readonly<{ visualization: ChatVisualization }>) {
  if (visualization.type === "kpi_grid") {
    return <KpiGridWidget visualization={visualization} />;
  }
  if (visualization.type === "table") {
    return <DataTableWidget visualization={visualization} />;
  }
  if (visualization.chart_kind === "horizontal_bar") {
    return <HorizontalBarChart visualization={visualization} />;
  }
  if (visualization.chart_kind === "donut") {
    return <DonutChart visualization={visualization} />;
  }
  return <VerticalBarChart visualization={visualization} />;
}

export function ChatVisualizations({
  visualizations,
  expanded,
  onToggleExpand,
}: Readonly<{
  visualizations: readonly ChatVisualization[];
  expanded?: boolean;
  onToggleExpand?: () => void;
}>) {
  if (!visualizations.length) {
    return null;
  }
  return (
    <div
      aria-label="Bảng thống kê trực quan"
      className="@container mt-2.5 grid gap-2.5"
    >
      <div className="flex items-center justify-between gap-2 text-[0.72rem] text-muted-foreground">
        <span className="inline-flex items-center gap-1 font-medium text-foreground">
          <BarChart3 className="size-3.5 text-[#5645d4]" aria-hidden />
          Thống kê trực quan
        </span>
        {onToggleExpand ? (
          <Button
            type="button"
            variant="ghost"
            size="xs"
            className="h-6 gap-1 px-1.5 text-[0.7rem]"
            onClick={onToggleExpand}
          >
            {expanded ? (
              <>
                <Minimize2 className="size-3" aria-hidden />
                Thu gọn bảng
              </>
            ) : (
              <>
                <Maximize2 className="size-3" aria-hidden />
                Mở rộng bảng
              </>
            )}
          </Button>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-2.5 @lg:grid-cols-2">
        {visualizations.map((visualization, index) => (
          <VisualizationItem
            key={`${visualization.type}-${visualization.title}-${index}`}
            visualization={visualization}
          />
        ))}
      </div>
    </div>
  );
}
