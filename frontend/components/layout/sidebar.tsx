"use client";

import { BarChart3, FileText, FlaskConical, LayoutDashboard, LineChart, LogOut, MessageSquare, MessagesSquare, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/documents", label: "Documents", icon: FileText },
  { href: "/chat", label: "Chat", icon: MessageSquare },
  { href: "/conversations", label: "Conversations", icon: MessagesSquare },
  { href: "/evaluations", label: "Evaluations", icon: FlaskConical },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();

  return (
    <aside className="flex w-60 shrink-0 flex-col bg-sidebar text-white">
      <div className="flex items-center gap-2 px-5 py-5">
        <LineChart className="h-5 w-5 text-emerald-300" />
        <span className="text-lg font-semibold tracking-tight">FinAgent</span>
      </div>
      <nav className="flex-1 space-y-0.5 px-3">
        {NAV.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className={cn(
              "flex items-center gap-3 rounded-md px-3 py-2 text-sm text-white/70 transition-colors hover:bg-white/10 hover:text-white",
              pathname.startsWith(href) && "bg-white/10 font-medium text-white",
            )}
          >
            <Icon className="h-4 w-4" />
            {label}
          </Link>
        ))}
      </nav>
      <div className="border-t border-white/10 p-4">
        <p className="truncate text-xs text-white/60">{user?.email}</p>
        <button
          onClick={() => {
            logout();
            router.replace("/login");
          }}
          className="mt-2 flex items-center gap-2 text-xs text-white/70 hover:text-white"
        >
          <LogOut className="h-3.5 w-3.5" /> Sign out
        </button>
      </div>
    </aside>
  );
}
