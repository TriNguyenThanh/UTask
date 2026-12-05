import { useId, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { newIdempotencyKey } from "@/lib/api/idempotency";

/** Mounted only while open so each command starts with an empty reason. */
export function LifecycleReasonDialog({ title, description, confirmLabel, pending, version, onConfirm, onClose }: Readonly<{
  title: string; description: string; confirmLabel: string; pending: boolean; version?: number;
  onConfirm: (reason: string, idempotencyKey: string) => void; onClose: () => void;
}>) {
  const id = useId();
  const [reason, setReason] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const intent = useRef<{ reason: string; version?: number; key: string } | null>(null);
  const trimmed = reason.trim();
  const invalid = trimmed.length < 1 || trimmed.length > 500;
  return <Dialog open onOpenChange={(open) => { if (!open && !pending) onClose(); }}>
    <DialogContent>
      <form noValidate onSubmit={(event) => {
        event.preventDefault();
        setSubmitted(true);
        if (invalid || pending) return;
        if (!intent.current || intent.current.reason !== trimmed || intent.current.version !== version) {
          intent.current = { reason: trimmed, version, key: newIdempotencyKey() };
        }
        onConfirm(trimmed, intent.current.key);
      }}>
        <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>{description}</DialogDescription></DialogHeader>
        <div className="space-y-2 py-4">
          <Label htmlFor={id}>Lý do</Label>
          <Textarea id={id} value={reason} disabled={pending} onChange={(event) => setReason(event.target.value)} aria-invalid={submitted && invalid} aria-describedby={`${id}-help`} />
          <p id={`${id}-help`} role={submitted && invalid ? "alert" : undefined} className="text-sm text-muted-foreground">{submitted && invalid ? "Vui lòng nhập lý do từ 1 đến 500 ký tự." : "Từ 1 đến 500 ký tự; lý do được ghi vào lịch sử."}</p>
        </div>
        <DialogFooter><Button type="button" variant="outline" disabled={pending} onClick={onClose}>Hủy</Button><Button type="submit" disabled={pending}>{pending ? "Đang xử lý…" : confirmLabel}</Button></DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}
