"use client";

import { MessageSquare, Trash2 } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Empty, Skeleton } from "@/components/ui/skeleton";
import { useConversations, useDeleteConversation } from "@/hooks/queries";
import { formatDate } from "@/lib/utils";

export default function ConversationsPage() {
  const { data, isLoading } = useConversations();
  const del = useDeleteConversation();

  return (
    <>
      <PageHeader title="Conversations" description="Your previous analyses. Conversations keep context, so follow-up questions work." />
      <div className="p-8">
        {isLoading ? (
          <Skeleton className="h-40" />
        ) : !data?.length ? (
          <Empty title="No conversations yet" hint="Start one from the Chat page." />
        ) : (
          <ul className="divide-y rounded-lg border bg-card">
            {data.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 px-4 py-3 hover:bg-muted/30">
                <Link href={`/chat?c=${c.id}`} className="flex min-w-0 flex-1 items-center gap-3">
                  <MessageSquare className="h-4 w-4 shrink-0 text-primary" />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">{c.title}</p>
                    <p className="text-xs text-muted-foreground">Updated {formatDate(c.updated_at)}</p>
                  </div>
                </Link>
                <Button variant="ghost" size="icon" aria-label={`Delete ${c.title}`} onClick={() => confirm("Delete this conversation?") && del.mutate(c.id)}>
                  <Trash2 className="h-4 w-4 text-muted-foreground" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
