"use client";

import { LineChart } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/stores/auth";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const { login, register } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await (isLogin ? login : register)(email, password);
      router.replace("/dashboard");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-sidebar to-primary p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2 text-white">
          <LineChart className="h-6 w-6 text-emerald-300" />
          <span className="text-xl font-semibold tracking-tight">FinAgent</span>
        </div>
        <Card>
          <CardHeader>
            <CardTitle className="text-base">{isLogin ? "Sign in" : "Create your account"}</CardTitle>
            <CardDescription>Stateful multi-agent financial document intelligence</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="space-y-3">
              <Input type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
              <Input
                type="password"
                placeholder={isLogin ? "Password" : "Password (min 8 characters)"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={isLogin ? 1 : 8}
                autoComplete={isLogin ? "current-password" : "new-password"}
              />
              {error && <p className="text-xs text-danger">{error}</p>}
              <Button type="submit" className="w-full" disabled={busy}>
                {busy ? "Please wait…" : isLogin ? "Sign in" : "Create account"}
              </Button>
            </form>
            <p className="mt-4 text-center text-xs text-muted-foreground">
              {isLogin ? "No account yet? " : "Already registered? "}
              <Link className="font-medium text-primary underline" href={isLogin ? "/register" : "/login"}>
                {isLogin ? "Register" : "Sign in"}
              </Link>
            </p>
          </CardContent>
        </Card>
        <p className="mt-4 text-center text-[11px] text-white/60">Research and document-analysis tool — not investment advice.</p>
      </div>
    </main>
  );
}
