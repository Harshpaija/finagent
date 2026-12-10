"use client";

import { FlaskConical, Loader2 } from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { LatencyTokensChart, SystemComparisonChart } from "@/components/charts/metric-charts";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, Skeleton } from "@/components/ui/skeleton";
import { useEvaluationSummary, useRunEvaluation } from "@/hooks/queries";
import { formatDate, pct } from "@/lib/utils";
import type { EvalMetrics } from "@/types";

const NAMES: Record<string, string> = { baseline: "Baseline RAG", multi_agent: "Multi-agent" };
const ROWS: [keyof EvalMetrics, string][] = [
  ["faithfulness", "Faithfulness"],
  ["relevance", "Answer relevance"],
  ["context_precision", "Context precision"],
  ["context_recall", "Context recall"],
  ["citation_accuracy", "Citation accuracy"],
  ["calc_accuracy", "Answer / calculation accuracy"],
  ["hallucination_rate", "Hallucination rate"],
];

export default function EvaluationsPage() {
  const { data, isLoading } = useEvaluationSummary();
  const run = useRunEvaluation();
  const latest = data?.latest;
  const systems = latest ? Object.keys(latest.systems) : [];

  return (
    <>
      <PageHeader
        title="Evaluations"
        description="Baseline RAG vs. the multi-agent system on the benchmark. Only numbers from real runs are shown."
        actions={
          <Button onClick={() => run.mutate({ system: "both", limit: 50 })} disabled={run.isPending}>
            {run.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <FlaskConical className="h-4 w-4" />}
            {run.isPending ? "Running benchmark…" : "Run benchmark (50 questions)"}
          </Button>
        }
      />
      <div className="space-y-6 p-8">
        {run.isError && <p className="text-sm text-danger">Run failed: {(run.error as Error).message}</p>}
        {isLoading ? (
          <Skeleton className="h-64" />
        ) : !latest ? (
          <Card>
            <CardContent>
              <Empty
                title="No evaluation runs yet"
                hint="Ingest the benchmark fixtures (python evaluation/ingest_fixtures.py) while signed in as the same user, then run the benchmark. See evaluation/README.md."
              />
            </CardContent>
          </Card>
        ) : (
          <>
            <p className="text-xs text-muted-foreground">
              Latest run <code>{latest.run_id}</code> · {formatDate(latest.created_at)} · {systems.map((s) => `${NAMES[s] ?? s}: ${latest.systems[s].n} questions`).join(" · ")}
            </p>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>RAG performance</CardTitle>
                  <CardDescription>Higher is better, except hallucination rate.</CardDescription>
                </CardHeader>
                <CardContent>
                  <table className="w-full text-sm">
                    <thead className="text-left text-xs text-muted-foreground">
                      <tr>
                        <th className="pb-2 font-medium">Metric</th>
                        {systems.map((s) => (
                          <th key={s} className="pb-2 text-right font-medium">
                            {NAMES[s] ?? s}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {ROWS.map(([k, label]) => (
                        <tr key={k} className="border-t">
                          <td className="py-2">{label}</td>
                          {systems.map((s) => (
                            <td key={s} className="py-2 text-right tabular-nums">
                              {pct(latest.systems[s][k] as number | null)}
                            </td>
                          ))}
                        </tr>
                      ))}
                      <tr className="border-t">
                        <td className="py-2">Average latency</td>
                        {systems.map((s) => (
                          <td key={s} className="py-2 text-right tabular-nums">
                            {latest.systems[s].avg_latency != null ? `${latest.systems[s].avg_latency!.toFixed(1)}s` : "n/a"}
                          </td>
                        ))}
                      </tr>
                      <tr className="border-t">
                        <td className="py-2">Average tokens / query</td>
                        {systems.map((s) => (
                          <td key={s} className="py-2 text-right tabular-nums">
                            {latest.systems[s].avg_tokens != null ? Math.round(latest.systems[s].avg_tokens!).toLocaleString() : "n/a"}
                          </td>
                        ))}
                      </tr>
                    </tbody>
                  </table>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Quality by system</CardTitle>
                </CardHeader>
                <CardContent>
                  <SystemComparisonChart run={latest} />
                </CardContent>
              </Card>
            </div>
            <Card>
              <CardHeader>
                <CardTitle>Latency &amp; token usage</CardTitle>
              </CardHeader>
              <CardContent>
                <LatencyTokensChart run={latest} />
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </>
  );
}
