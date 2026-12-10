import { Badge } from "@/components/ui/badge";
import type { DocStatus } from "@/types";

const STAGES: DocStatus[] = ["Uploading", "Processing", "Chunking", "Embedding", "Indexing", "Ready"];

export function StatusBadge({ status }: { status: DocStatus }) {
  const tone = status === "Ready" ? "success" : status === "Failed" ? "danger" : "info";
  return <Badge tone={tone}>{status !== "Ready" && status !== "Failed" && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-primary" />}{status}</Badge>;
}

export function StageProgress({ status }: { status: DocStatus }) {
  const idx = status === "Failed" ? 0 : STAGES.indexOf(status);
  const pct = status === "Failed" ? 100 : ((idx + 1) / STAGES.length) * 100;
  return (
    <div className="h-1.5 w-28 overflow-hidden rounded-full bg-muted">
      <div className={`h-full rounded-full transition-all ${status === "Failed" ? "bg-danger" : status === "Ready" ? "bg-success" : "bg-primary"}`} style={{ width: `${pct}%` }} />
    </div>
  );
}
