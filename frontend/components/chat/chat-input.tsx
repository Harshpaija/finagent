"use client";

import { ArrowUp, Square } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { useDocuments } from "@/hooks/queries";
import { cn } from "@/lib/utils";
import { useChat } from "@/stores/chat";

export function ChatInput({ onSend }: { onSend: (q: string) => void }) {
  const [value, setValue] = useState("");
  const { isStreaming, stop, selectedDocIds, setSelectedDocs } = useChat();
  const { data: docs } = useDocuments();
  const ready = (docs ?? []).filter((d) => d.processing_status === "Ready");

  function submit() {
    const q = value.trim();
    if (!q || isStreaming) return;
    setValue("");
    onSend(q);
  }

  return (
    <div className="border-t bg-card px-6 py-4">
      {ready.length > 0 && (
        <div className="mb-2 flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted-foreground">Search in:</span>
          <button onClick={() => setSelectedDocs([])} className={cn("rounded-full border px-2.5 py-0.5", selectedDocIds.length === 0 ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground")}>
            All documents
          </button>
          {ready.map((d) => {
            const on = selectedDocIds.includes(d.id);
            return (
              <button
                key={d.id}
                onClick={() => setSelectedDocs(on ? selectedDocIds.filter((x) => x !== d.id) : [...selectedDocIds, d.id])}
                className={cn("max-w-[200px] truncate rounded-full border px-2.5 py-0.5", on ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground")}
                title={d.filename}
              >
                {d.filename}
              </button>
            );
          })}
        </div>
      )}
      <div className="flex items-end gap-2 rounded-xl border bg-background p-2 focus-within:ring-2 focus-within:ring-primary/30">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          rows={1}
          placeholder={ready.length ? "Ask about revenue, margins, growth, risks…" : "Upload a document first to start asking questions"}
          className="max-h-40 min-h-[2.25rem] flex-1 resize-none bg-transparent px-2 py-1.5 text-sm outline-none placeholder:text-muted-foreground"
        />
        {isStreaming ? (
          <Button size="icon" variant="outline" onClick={stop} aria-label="Stop generating">
            <Square className="h-3.5 w-3.5" />
          </Button>
        ) : (
          <Button size="icon" onClick={submit} disabled={!value.trim()} aria-label="Send">
            <ArrowUp className="h-4 w-4" />
          </Button>
        )}
      </div>
      <p className="mt-1.5 text-center text-[11px] text-muted-foreground">Answers come only from your documents and are checked by a verification agent. Not investment advice.</p>
    </div>
  );
}
