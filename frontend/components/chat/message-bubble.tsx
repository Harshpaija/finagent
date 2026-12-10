"use client";

import { Check, Copy, RefreshCw, ShieldAlert, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { AgentActivity } from "@/components/agents/agent-activity";
import { CalculationCard } from "@/components/charts/financial-chart";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useChat } from "@/stores/chat";
import type { Citation, Message } from "@/types";

const CITE_RE = /\[([^\[\]]+?),\s*p\.?\s*(\d+)\]/g;
const norm = (s: string) => s.toLowerCase().replace(/\.(pdf|txt|docx)$/, "").replace(/[_\-\s]+/g, " ").trim();

/** Turn inline "[Doc, p.N]" markers into links the renderer can make clickable. */
function linkCitations(text: string, citations: Citation[]): string {
  return text.replace(CITE_RE, (_m, doc: string, page: string) => {
    const idx = citations.findIndex((c) => norm(c.document) === norm(doc) && c.page === Number(page));
    return idx >= 0 ? `[${doc}, p.${page}](cite:${idx})` : `[${doc}, p.${page}]`;
  });
}

export function MessageBubble({ message, isLast, onRegenerate }: { message: Message; isLast: boolean; onRegenerate: () => void }) {
  const { openCitation, setFeedback, isStreaming } = useChat();
  const [copied, setCopied] = useState(false);
  const isUser = message.role === "user";
  const content = useMemo(() => linkCitations(message.content, message.citations), [message.content, message.citations]);

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[75%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground">{message.content}</div>
      </div>
    );
  }

  const v = message.verification;
  return (
    <div className="flex gap-3">
      <div className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-accent-foreground">FA</div>
      <div className="min-w-0 max-w-[85%] flex-1">
        <AgentActivity steps={message.workflow ?? []} live={!!message.streaming} />
        {message.calculations && message.calculations.length > 0 && (
          <div className="mb-3 grid gap-2 sm:grid-cols-2">
            {message.calculations.map((c, i) => (
              <CalculationCard key={i} calc={c} />
            ))}
          </div>
        )}
        <div className="prose-fin rounded-2xl rounded-tl-sm border bg-card px-4 py-3 text-sm">
          {message.content ? (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              urlTransform={(url) => url}
              components={{
                a: ({ href, children }) => {
                  if (href?.startsWith("cite:")) {
                    const c = message.citations[Number(href.slice(5))];
                    return (
                      <button
                        onClick={() => openCitation(c)}
                        className="mx-0.5 inline rounded bg-accent px-1.5 py-0.5 align-baseline text-[11px] font-medium text-accent-foreground no-underline hover:bg-accent/70"
                      >
                        {children}
                      </button>
                    );
                  }
                  return (
                    <a href={href} target="_blank" rel="noopener noreferrer">
                      {children}
                    </a>
                  );
                },
              }}
            >
              {content}
            </ReactMarkdown>
          ) : message.streaming ? (
            <span className="text-muted-foreground">Working on it…</span>
          ) : null}
          {message.streaming && message.content && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-primary align-middle" />}
        </div>

        {message.error && <p className="mt-2 text-xs text-danger">{message.error}</p>}

        {!message.streaming && (
          <div className="mt-1.5 flex items-center gap-1 text-muted-foreground">
            {v && (
              <span className={cn("mr-2 flex items-center gap-1 text-xs", v.recommendation === "PASS" ? "text-success" : "text-warning")}>
                {v.recommendation === "PASS" ? <ShieldCheck className="h-3.5 w-3.5" /> : <ShieldAlert className="h-3.5 w-3.5" />}
                {v.recommendation === "PASS" ? `Verified · evidence score ${(v.confidence * 100).toFixed(0)}%` : "Could not be fully verified"}
              </span>
            )}
            <Button
              variant="ghost"
              size="icon"
              aria-label="Copy answer"
              onClick={async () => {
                await navigator.clipboard.writeText(message.content);
                setCopied(true);
                setTimeout(() => setCopied(false), 1500);
              }}
            >
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            </Button>
            {isLast && (
              <Button variant="ghost" size="icon" aria-label="Regenerate" disabled={isStreaming} onClick={onRegenerate}>
                <RefreshCw className="h-3.5 w-3.5" />
              </Button>
            )}
            <Button variant="ghost" size="icon" aria-label="Good answer" onClick={() => setFeedback(message.id, "up")}>
              <ThumbsUp className={cn("h-3.5 w-3.5", message.feedback === "up" && "fill-success text-success")} />
            </Button>
            <Button variant="ghost" size="icon" aria-label="Bad answer" onClick={() => setFeedback(message.id, "down")}>
              <ThumbsDown className={cn("h-3.5 w-3.5", message.feedback === "down" && "fill-danger text-danger")} />
            </Button>
          </div>
        )}

        {message.citations.length > 0 && !message.streaming && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {message.citations.map((c) => (
              <button
                key={c.index}
                onClick={() => openCitation(c)}
                className="rounded-md border bg-card px-2 py-1 text-left text-[11px] hover:border-primary/50"
              >
                <span className="font-medium">{c.document}</span> · p.{c.page}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
