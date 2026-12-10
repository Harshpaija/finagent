"use client";

import { Plus } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "@/components/layout/page-header";
import { SourceDrawer } from "@/components/sources/source-drawer";
import { Button } from "@/components/ui/button";
import { useChat } from "@/stores/chat";
import { ChatInput } from "./chat-input";
import { MessageBubble } from "./message-bubble";

const SUGGESTIONS = [
  "What was the company's revenue in the latest fiscal year?",
  "What was the percentage increase in revenue between the first and last year reported?",
  "Revenue increased but net income decreased. Why?",
  "Compare revenue growth across the uploaded companies.",
];

export function ChatView() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const { messages, conversationId, send, regenerate, newConversation, loadConversation, isStreaming } = useChat();
  const bottomRef = useRef<HTMLDivElement>(null);
  const urlId = params.get("c");

  // keep the store in sync with ?c=<conversation id>
  useEffect(() => {
    if (urlId && urlId !== conversationId && !isStreaming) loadConversation(urlId).catch(() => router.replace("/chat"));
    if (!urlId && conversationId && !isStreaming) newConversation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [urlId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  const onConversation = (id: string) => {
    router.replace(`/chat?c=${id}`);
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };
  const afterSend = (q: string) => send(q, onConversation).then(() => qc.invalidateQueries({ queryKey: ["analytics"] }));

  return (
    <div className="flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <PageHeader
          title="Chat"
          description="Ask questions across your documents. Every claim is cited and verified."
          actions={
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                newConversation();
                router.replace("/chat");
              }}
            >
              <Plus className="h-4 w-4" /> New conversation
            </Button>
          }
        />
        <div className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto max-w-3xl space-y-6">
            {messages.length === 0 ? (
              <div className="py-16 text-center">
                <h2 className="text-lg font-semibold">What would you like to know?</h2>
                <p className="mt-1 text-sm text-muted-foreground">Try one of these:</p>
                <div className="mx-auto mt-5 grid max-w-xl gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} onClick={() => afterSend(s)} className="rounded-lg border bg-card px-4 py-2.5 text-left text-sm hover:border-primary/50">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, i) => (
                <MessageBubble key={m.id} message={m} isLast={i === messages.length - 1} onRegenerate={() => regenerate(onConversation)} />
              ))
            )}
            <div ref={bottomRef} />
          </div>
        </div>
        <ChatInput onSend={afterSend} />
      </div>
      <SourceDrawer />
    </div>
  );
}
