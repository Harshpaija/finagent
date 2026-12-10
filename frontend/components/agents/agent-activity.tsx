"use client";

import { CheckCircle2, ChevronDown, Loader2, XCircle } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";
import type { AgentStep } from "@/types";

const LABEL: Record<string, string> = {
  supervisor: "Supervisor",
  retrieval: "Retrieval",
  calculation: "Calculation",
  research: "Research",
  response: "Response",
  verification: "Verification",
  finalize: "Final answer",
};

/** High-level workflow status only — no chain-of-thought is ever exposed. */
export function AgentActivity({ steps, live }: { steps: AgentStep[]; live: boolean }) {
  const [open, setOpen] = useState(true);
  if (!steps.length) return null;
  const running = steps.some((s) => s.status === "running");

  return (
    <div className="mb-3 rounded-md border bg-muted/40 text-xs">
      <button onClick={() => setOpen((o) => !o)} className="flex w-full items-center justify-between px-3 py-2 font-medium">
        <span className="flex items-center gap-2">
          {live && running ? <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" /> : <CheckCircle2 className="h-3.5 w-3.5 text-success" />}
          AI Workflow
        </span>
        <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <ul className="space-y-1 border-t px-3 py-2">
          {steps.map((s, i) => (
            <li key={i} className="flex items-start gap-2">
              {s.status === "running" ? (
                <Loader2 className="mt-0.5 h-3.5 w-3.5 shrink-0 animate-spin text-primary" />
              ) : s.status === "failed" ? (
                <XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-danger" />
              ) : (
                <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success" />
              )}
              <span>
                <span className="font-medium">{LABEL[s.agent] ?? s.agent}</span>
                {s.detail && <span className="text-muted-foreground"> — {s.detail}</span>}
                {s.latency_ms != null && s.status === "completed" && <span className="text-muted-foreground"> ({(s.latency_ms / 1000).toFixed(1)}s)</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
