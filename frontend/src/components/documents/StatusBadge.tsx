import { AlertCircle, CheckCircle2, Clock, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { DocumentStatus } from "@/types/api";

const STATUS_META: Record<
  DocumentStatus,
  { label: string; variant: "default" | "secondary" | "success" | "warning" | "destructive" }
> = {
  uploaded: { label: "Queued", variant: "secondary" },
  parsing: { label: "Parsing", variant: "default" },
  ocr: { label: "Running OCR", variant: "default" },
  chunking: { label: "Chunking", variant: "default" },
  embedding: { label: "Indexing", variant: "default" },
  summarizing: { label: "Summarizing", variant: "warning" },
  ready: { label: "Ready", variant: "success" },
  failed: { label: "Failed", variant: "destructive" },
};

export function StatusBadge({ status }: { status: DocumentStatus }) {
  const meta = STATUS_META[status] || { label: status, variant: "secondary" as const };
  const isSpinning = ["parsing", "ocr", "chunking", "embedding", "summarizing"].includes(status);

  return (
    <Badge variant={meta.variant} className="font-medium">
      {status === "ready" && <CheckCircle2 className="h-3 w-3" />}
      {status === "failed" && <AlertCircle className="h-3 w-3" />}
      {status === "uploaded" && <Clock className="h-3 w-3" />}
      {isSpinning && <Loader2 className="h-3 w-3 animate-spin" />}
      {meta.label}
    </Badge>
  );
}
