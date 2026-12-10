"use client";

import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_URL } from "@/lib/api";
import { useAuth } from "@/stores/auth";

export default function SettingsPage() {
  const { user } = useAuth();
  const rows: [string, string][] = [
    ["Email", user?.email ?? ""],
    ["Account created", user ? new Date(user.created_at).toLocaleString() : ""],
    ["API endpoint", API_URL],
  ];
  return (
    <>
      <PageHeader title="Settings" description="Account and environment information." />
      <div className="max-w-2xl space-y-6 p-8">
        <Card>
          <CardHeader>
            <CardTitle>Account</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="divide-y text-sm">
              {rows.map(([k, v]) => (
                <div key={k} className="flex justify-between py-2.5">
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="font-medium">{v}</dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Model configuration</CardTitle>
            <CardDescription>
              The LLM and embedding providers are server-side settings (<code>LLM_PROVIDER</code>, <code>LLM_MODEL</code>, <code>EMBEDDING_PROVIDER</code> in <code>.env</code>). Change them there and restart the backend.
            </CardDescription>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Scope</CardTitle>
            <CardDescription>FinAgent is a research and document-analysis tool. It does not provide investment advice, recommendations or price predictions.</CardDescription>
          </CardHeader>
        </Card>
      </div>
    </>
  );
}
