"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatNumber } from "@/lib/utils";
import type { CalculationResult } from "@/types";

/** Structured result of a deterministic calculation, with an optional before/after chart. */
export function CalculationCard({ calc }: { calc: CalculationResult }) {
  if (calc.error) {
    return (
      <Card className="border-warning/40">
        <CardContent className="p-3 text-xs text-warning">
          {calc.label}: could not be computed — {calc.error}
        </CardContent>
      </Card>
    );
  }
  const i = calc.inputs;
  const series: { name: string; value: number }[] = [];
  if (typeof i.old === "number" && typeof i.new === "number") series.push({ name: "Start", value: i.old }, { name: "End", value: i.new });
  else if (typeof i.start === "number" && typeof i.end === "number") series.push({ name: "Start", value: i.start }, { name: "End", value: i.end });
  else if (Array.isArray(i.values)) i.values.forEach((v, idx) => series.push({ name: `#${idx + 1}`, value: v }));

  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="flex items-center justify-between">
          {calc.label}
          {calc.verified_inputs === false && <span className="text-[11px] font-normal text-warning">inputs not matched to source text</span>}
        </CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-2xl font-semibold tabular-nums text-primary">
          {calc.result != null ? formatNumber(calc.result) : "—"}
          <span className="ml-1 text-base font-normal text-muted-foreground">{calc.unit}</span>
        </p>
        {calc.formula && <p className="mt-0.5 text-xs text-muted-foreground">{calc.formula}</p>}
        {series.length > 1 && (
          <div className="mt-3 h-28">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={series} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} strokeDasharray="3 3" />
                <XAxis dataKey="name" tickLine={false} axisLine={false} fontSize={11} />
                <YAxis width={48} tickLine={false} axisLine={false} fontSize={11} tickFormatter={(v) => formatNumber(v)} />
                <Tooltip formatter={(v: number) => formatNumber(v)} />
                <Bar dataKey="value" fill="hsl(222 60% 22%)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        {calc.sources.length > 0 && (
          <p className="mt-2 text-[11px] text-muted-foreground">
            Inputs from: {calc.sources.map((s) => `${s.document} p.${s.page}`).join(", ")}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
