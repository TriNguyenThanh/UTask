import { ShieldAlert } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { AiContextNotes } from "@/features/projects/components/ai/AiContextNotes";
import { AiRunStatus } from "@/features/projects/components/ai/AiRunStatus";
import type { AiContextDto, AiOverallRiskLevelDto, AiRiskAnalysisResultDto, AiRiskDto } from "@/lib/api/ai/dto";
import { useAiRequest } from "@/lib/query/aiHooks";
import { cn } from "@/lib/utils";

const LEVEL_LABEL: Record<AiOverallRiskLevelDto, string> = {
  none: "Chưa thấy rủi ro",
  low: "Rủi ro thấp",
  medium: "Rủi ro trung bình",
  high: "Rủi ro cao",
  critical: "Rủi ro nghiêm trọng",
  unknown: "Chưa đủ dữ liệu để đánh giá",
};

const LEVEL_STYLE: Record<AiOverallRiskLevelDto, string> = {
  none: "border-emerald-200 bg-emerald-50 text-emerald-800",
  low: "border-sky-200 bg-sky-50 text-sky-800",
  medium: "border-amber-200 bg-amber-50 text-amber-800",
  high: "border-orange-300 bg-orange-50 text-orange-800",
  critical: "border-red-300 bg-red-50 text-red-800",
  unknown: "border-border bg-muted text-muted-foreground",
};

const EVIDENCE_SOURCE: Record<AiRiskDto["evidence"][number]["source_type"], string> = {
  progress_metric: "chỉ số tiến độ",
  task: "nhiệm vụ",
  sprint: "sprint",
  github_activity: "hoạt động GitHub",
};

function LevelBadge({ level }: Readonly<{ level: AiOverallRiskLevelDto }>) {
  return (
    <span className={cn("inline-flex shrink-0 rounded border px-1.5 py-0.5 text-[11px] font-semibold", LEVEL_STYLE[level])}>
      {LEVEL_LABEL[level]}
    </span>
  );
}

/** Căn cứ không lặp lại: cùng loại nguồn và cùng ngày chỉ hiện một lần (`source_id` là mã nội bộ nên không hiện). */
export function evidenceLabels(evidence: AiRiskDto["evidence"]): string[] {
  const labels = evidence.map((item) => {
    const source = EVIDENCE_SOURCE[item.source_type] ?? item.source_type;
    const when = new Date(item.observed_at);
    return Number.isNaN(when.getTime()) ? source : `${source} (${when.toLocaleDateString("vi-VN")})`;
  });
  return [...new Set(labels)];
}

function RiskCard({ risk }: Readonly<{ risk: AiRiskDto }>) {
  const evidence = evidenceLabels(risk.evidence);
  return (
    <li className="space-y-2 rounded-md border p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <LevelBadge level={risk.level} />
        <h3 className="font-medium">{risk.title}</h3>
      </div>
      <p className="text-muted-foreground">{risk.reason}</p>
      {evidence.length > 0 ? <p className="text-xs text-muted-foreground">Căn cứ: {evidence.join("; ")}</p> : null}
      {risk.suggested_actions.length > 0 ? (
        <div className="space-y-1">
          <p className="text-xs font-medium">Nên làm</p>
          <ul className="list-disc space-y-0.5 pl-4 text-xs">
            {risk.suggested_actions.map((action) => (
              <li key={action}>{action}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </li>
  );
}

export interface AiRiskTarget {
  type: "project" | "sprint";
  id: string;
}

/**
 * Nút "AI phân tích rủi ro" (chỉ đọc): AI đánh giá dự án hoặc sprint, không tạo hay sửa dữ liệu.
 * Đóng hộp là bỏ kết quả; Ngừng chờ chỉ dừng chờ ở trình duyệt (request vẫn chạy ở server).
 */
export function AiRiskButton({
  target,
  label = "AI phân tích rủi ro",
  triggerSize = "sm",
}: Readonly<{ target: AiRiskTarget; label?: string; triggerSize?: "xs" | "sm" }>) {
  const [open, setOpen] = useState(false);
  const [outcome, setOutcome] = useState<{ result: AiRiskAnalysisResultDto; context: AiContextDto } | null>(null);
  const ai = useAiRequest<AiRiskAnalysisResultDto>();
  const controller = useRef<AbortController | null>(null);
  const { reset: resetAi } = ai;
  const scope = target.type === "sprint" ? "sprint" : "dự án";

  const abort = useCallback(() => {
    controller.current?.abort();
    controller.current = null;
  }, []);

  useEffect(() => abort, [abort]);

  function show(next: boolean) {
    abort();
    setOpen(next);
    if (next) {
      setOutcome(null);
      resetAi();
    }
  }

  function analyze() {
    abort();
    const current = new AbortController();
    controller.current = current;
    setOutcome(null);
    ai.mutate(
      { body: { intent: "risk_analysis", target: { type: target.type, id: target.id }, input: {} }, signal: current.signal },
      { onSuccess: ({ result, context }) => setOutcome({ result, context }) },
    );
  }

  function cancel() {
    abort();
    resetAi();
  }

  return (
    <>
      <Button type="button" variant="outline" size={triggerSize} onClick={() => show(true)}>
        <ShieldAlert aria-hidden />
        {label}
      </Button>
      <Dialog open={open} onOpenChange={show}>
        {/* Panel issue lắng nghe Escape ở document; chặn lan để Escape chỉ đóng hộp này. */}
        <DialogContent
          className="max-h-[90vh] overflow-y-auto sm:max-w-2xl"
          onEscapeKeyDown={(event) => event.stopPropagation()}
        >
          <DialogHeader>
            <DialogTitle>AI phân tích rủi ro</DialogTitle>
            <DialogDescription>
              AI đọc tiến độ và hoạt động của {scope} rồi nêu các rủi ro cần chú ý. Kết quả chỉ để tham khảo; AI không
              thay đổi dữ liệu nào.
            </DialogDescription>
          </DialogHeader>

          {outcome === null ? (
            <div className="space-y-4">
              <AiRunStatus pending={ai.isPending} error={ai.error} onCancel={cancel} />
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => show(false)}>
                  Đóng
                </Button>
                <Button type="button" onClick={analyze} disabled={ai.isPending}>
                  Phân tích
                </Button>
              </DialogFooter>
            </div>
          ) : (
            <div className="space-y-4">
              <p className="flex flex-wrap items-center gap-2 text-sm">
                Đánh giá chung: <LevelBadge level={outcome.result.overall_level} />
              </p>
              <AiContextNotes warnings={outcome.result.limitations} context={outcome.context} />
              {outcome.result.risks.length === 0 ? (
                <p className="text-sm text-muted-foreground">AI không nêu rủi ro cụ thể nào.</p>
              ) : (
                <ul className="space-y-2" aria-label="Danh sách rủi ro">
                  {outcome.result.risks.map((risk, index) => (
                    <RiskCard key={`${risk.code}-${index}`} risk={risk} />
                  ))}
                </ul>
              )}
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => show(false)}>
                  Đóng
                </Button>
                <Button type="button" onClick={analyze} disabled={ai.isPending}>
                  Phân tích lại
                </Button>
              </DialogFooter>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
