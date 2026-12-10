"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/stat-card";
import { StatusBadge } from "@/components/documents/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, Skeleton } from "@/components/ui/skeleton";
import { useAnalytics, useConversations, useDocuments } from "@/hooks/queries";
import { formatDate } from "@/lib/utils";

export default function DashboardPage() {
  const { data: stats, isLoading } = useAnalytics();
  const { data: docs } = useDocuments();
  const { data: convs } = useConversations();

  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Financial document intelligence at a glance."
        actions={
          <Link href="/chat">
            <Button>
              Ask a question <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        }
      />
      <div className="space-y-6 p-8">
        {isLoading ? (
          <Skeleton className="h-24" />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Documents" value={stats?.totals.documents ?? 0} />
            <StatCard label="Conversations" value={stats?.totals.conversations ?? 0} />
            <StatCard label="Questions asked" value={stats?.totals.queries ?? 0} />
            <StatCard label="Avg. answer time" value={stats?.avg_latency_ms != null ? `${(stats.avg_latency_ms / 1000).toFixed(1)}s` : "n/a"} />
          </div>
        )}
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Recent documents</CardTitle>
            </CardHeader>
            <CardContent>
              {!docs?.length ? (
                <Empty title="No documents" hint="Upload a report on the Documents page." />
              ) : (
                <ul className="divide-y">
                  {docs.slice(0, 5).map((d) => (
                    <li key={d.id} className="flex items-center justify-between py-2.5 text-sm">
                      <span className="truncate pr-3">{d.filename}</span>
                      <StatusBadge status={d.processing_status} />
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Recent conversations</CardTitle>
            </CardHeader>
            <CardContent>
              {!convs?.length ? (
                <Empty title="No conversations" hint="Ask your first question in Chat." />
              ) : (
                <ul className="divide-y">
                  {convs.slice(0, 5).map((c) => (
                    <li key={c.id} className="py-2.5 text-sm">
                      <Link href={`/chat?c=${c.id}`} className="flex items-center justify-between hover:text-primary">
                        <span className="truncate pr-3">{c.title}</span>
                        <span className="shrink-0 text-xs text-muted-foreground">{formatDate(c.updated_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
