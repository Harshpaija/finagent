"use client";

import { AgentLatencyChart, TrendChart } from "@/components/charts/metric-charts";
import { PageHeader } from "@/components/layout/page-header";
import { StatCard } from "@/components/stat-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, Skeleton } from "@/components/ui/skeleton";
import { useAnalytics } from "@/hooks/queries";

export default function AnalyticsPage() {
  const { data, isLoading } = useAnalytics();

  return (
    <>
      <PageHeader title="Analytics" description="Usage and agent execution metrics for your workspace." />
      <div className="space-y-6 p-8">
        {isLoading || !data ? (
          <Skeleton className="h-64" />
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard label="Questions" value={data.totals.queries} />
              <StatCard label="Messages" value={data.totals.messages} />
              <StatCard label="Documents" value={data.totals.documents} hint={Object.entries(data.document_status).map(([k, v]) => `${v} ${k}`).join(" · ")} />
              <StatCard label="Avg. answer time" value={data.avg_latency_ms != null ? `${(data.avg_latency_ms / 1000).toFixed(1)}s` : "n/a"} />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Questions per day</CardTitle>
                </CardHeader>
                <CardContent>{data.daily_queries.length ? <TrendChart data={data.daily_queries} xKey="date" yKey="count" /> : <Empty title="No questions yet" />}</CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Average agent execution time</CardTitle>
                </CardHeader>
                <CardContent>{data.agent_stats.length ? <AgentLatencyChart data={data.agent_stats} /> : <Empty title="No agent runs yet" />}</CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </>
  );
}
