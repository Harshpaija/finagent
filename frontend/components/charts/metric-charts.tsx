"use client";

import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { EvalRun } from "@/types";

const COLORS: Record<string, string> = { baseline: "#94a3b8", multi_agent: "#0f766e" };
const NAMES: Record<string, string> = { baseline: "Baseline RAG", multi_agent: "Multi-agent" };

const QUALITY = [
  ["faithfulness", "Faithfulness"],
  ["relevance", "Relevance"],
  ["context_precision", "Ctx precision"],
  ["context_recall", "Ctx recall"],
  ["citation_accuracy", "Citation acc."],
  ["calc_accuracy", "Answer acc."],
] as const;

/** Grouped bars: one group per metric, one bar per system. Missing (null) metrics are shown as gaps, never as zero. */
export function SystemComparisonChart({ run }: { run: EvalRun }) {
  const systems = Object.keys(run.systems);
  const data = QUALITY.map(([key, label]) => ({
    metric: label,
    ...Object.fromEntries(systems.map((s) => [s, run.systems[s][key] == null ? null : +(run.systems[s][key]! * 100).toFixed(1)])),
  }));
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="metric" tickLine={false} axisLine={false} fontSize={11} />
          <YAxis domain={[0, 100]} tickLine={false} axisLine={false} fontSize={11} unit="%" />
          <Tooltip formatter={(v: number) => `${v}%`} />
          <Legend formatter={(v) => NAMES[v] ?? v} />
          {systems.map((s) => (
            <Bar key={s} dataKey={s} fill={COLORS[s] ?? "#64748b"} radius={[4, 4, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function LatencyTokensChart({ run }: { run: EvalRun }) {
  const systems = Object.keys(run.systems);
  const data = systems.map((s) => ({ system: NAMES[s] ?? s, latency: run.systems[s].avg_latency, tokens: run.systems[s].avg_tokens }));
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="system" tickLine={false} axisLine={false} fontSize={11} />
          <YAxis yAxisId="l" tickLine={false} axisLine={false} fontSize={11} unit="s" />
          <YAxis yAxisId="t" orientation="right" tickLine={false} axisLine={false} fontSize={11} />
          <Tooltip />
          <Legend />
          <Bar yAxisId="l" dataKey="latency" name="Avg latency (s)" fill="#0f766e" radius={[4, 4, 0, 0]} />
          <Bar yAxisId="t" dataKey="tokens" name="Avg tokens" fill="#1e3a8a" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TrendChart({ data, xKey, yKey, color = "#0f766e" }: { data: Record<string, number | string>[]; xKey: string; yKey: string; color?: string }) {
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey={xKey} tickLine={false} axisLine={false} fontSize={11} />
          <YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={11} />
          <Tooltip />
          <Line type="monotone" dataKey={yKey} stroke={color} strokeWidth={2} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function AgentLatencyChart({ data }: { data: { agent: string; avg_latency_ms: number }[] }) {
  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data.map((d) => ({ agent: d.agent, seconds: +(d.avg_latency_ms / 1000).toFixed(2) }))} layout="vertical" margin={{ top: 4, right: 12, left: 24, bottom: 0 }}>
          <CartesianGrid horizontal={false} strokeDasharray="3 3" />
          <XAxis type="number" tickLine={false} axisLine={false} fontSize={11} unit="s" />
          <YAxis type="category" dataKey="agent" tickLine={false} axisLine={false} fontSize={11} width={80} />
          <Tooltip formatter={(v: number) => `${v}s`} />
          <Bar dataKey="seconds" fill="#1e3a8a" radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
