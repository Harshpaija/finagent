"use client";

import { FileText, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Empty } from "@/components/ui/skeleton";
import { useDeleteDocument } from "@/hooks/queries";
import { formatBytes, formatDate } from "@/lib/utils";
import type { DocumentItem } from "@/types";
import { StageProgress, StatusBadge } from "./status-badge";

export function DocumentTable({ docs }: { docs: DocumentItem[] }) {
  const del = useDeleteDocument();
  if (!docs.length) return <Empty title="No documents yet" hint="Upload an annual report or financial statement to start asking questions." />;

  return (
    <div className="overflow-x-auto rounded-lg border bg-card">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-4 py-2.5 font-medium">Document</th>
            <th className="px-4 py-2.5 font-medium">Status</th>
            <th className="px-4 py-2.5 font-medium">Pages</th>
            <th className="px-4 py-2.5 font-medium">Size</th>
            <th className="px-4 py-2.5 font-medium">Uploaded</th>
            <th className="w-12" />
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => {
            const meta = d.doc_metadata as { company?: string; fiscal_years?: string[] };
            return (
              <tr key={d.id} className="border-b last:border-0 hover:bg-muted/30">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2.5">
                    <FileText className="h-4 w-4 shrink-0 text-primary" />
                    <div className="min-w-0">
                      <p className="truncate font-medium">{d.filename}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {[meta.company, meta.fiscal_years?.join(", ")].filter(Boolean).join(" · ") || d.file_type.toUpperCase()}
                      </p>
                      {d.error_message && <p className="text-xs text-danger">{d.error_message}</p>}
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3">
                  <div className="space-y-1.5">
                    <StatusBadge status={d.processing_status} />
                    <StageProgress status={d.processing_status} />
                  </div>
                </td>
                <td className="px-4 py-3 tabular-nums">{d.page_count || "—"}</td>
                <td className="px-4 py-3 tabular-nums">{formatBytes(d.file_size)}</td>
                <td className="px-4 py-3">{formatDate(d.created_at)}</td>
                <td className="px-2">
                  <Button
                    variant="ghost"
                    size="icon"
                    aria-label={`Delete ${d.filename}`}
                    disabled={del.isPending}
                    onClick={() => confirm(`Delete ${d.filename}? This also removes its indexed content.`) && del.mutate(d.id)}
                  >
                    <Trash2 className="h-4 w-4 text-muted-foreground" />
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
