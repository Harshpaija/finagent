"use client";

import { FileText, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useChat } from "@/stores/chat";

export function SourceDrawer() {
  const { activeCitation: c, openCitation } = useChat();
  if (!c) return null;
  return (
    <aside className="flex w-96 shrink-0 flex-col border-l bg-card" aria-label="Source details">
      <div className="flex items-center justify-between border-b px-4 py-3">
        <h2 className="text-sm font-semibold">Source</h2>
        <Button variant="ghost" size="icon" onClick={() => openCitation(null)} aria-label="Close source">
          <X className="h-4 w-4" />
        </Button>
      </div>
      <div className="space-y-4 overflow-y-auto p-4 text-sm">
        <div className="flex items-start gap-2">
          <FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          <div>
            <p className="font-medium">{c.document}</p>
            <p className="text-xs text-muted-foreground">Page {c.page}</p>
          </div>
        </div>
        <div className="flex gap-2">
          <Badge tone="info">Relevance score {c.score.toFixed(2)}</Badge>
        </div>
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">Extracted text</p>
          <pre className="whitespace-pre-wrap rounded-md bg-muted p-3 font-sans text-[13px] leading-relaxed">{c.content}</pre>
        </div>
      </div>
    </aside>
  );
}
