"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  BarChart3,
  CalendarClock,
  ExternalLink,
  Kanban,
  Layers,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Plug,
  Radio,
  Settings,
  ShieldAlert,
  UserPlus,
  Users,
  Workflow,
  X,
} from "lucide-react";
import { API_BASE_URL, getHealthStatus, getMe, logoutAccount } from "@/lib/api";
import type { AuthUser } from "@/lib/types";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  loading: true,
  refreshUser: async () => {},
});

export function useAuth() {
  return useContext(AuthContext);
}

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  matchPrefix?: boolean;
  roles?: string[];
}

const PRIMARY_NAV: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/leads", label: "Leads", icon: Users, matchPrefix: true },
  { href: "/pipeline", label: "Pipeline", icon: Kanban },
  { href: "/follow-ups", label: "Follow-ups", icon: CalendarClock },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
];

const WORKSPACE_NAV: NavItem[] = [
  { href: "/sources", label: "Lead Sources", icon: Radio },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/automation", label: "Automation", icon: Workflow },
  { href: "/team", label: "Team", icon: UserPlus },
  { href: "/audit-logs", label: "Audit Logs", icon: ShieldAlert, roles: ["OWNER", "ADMIN"] },
  { href: "/settings", label: "Settings", icon: Settings },
];

const PUBLIC_PREFIXES = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/accept-invite",
  "/submit-inquiry",
  "/thank-you",
  "/embed",
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  const isPublicRoute = PUBLIC_PREFIXES.some(
    (p) => pathname === p || pathname.startsWith(`${p}/`)
  );

  const [user, setUser] = useState<AuthUser | null>(null);
  const [authLoading, setAuthLoading] = useState(!isPublicRoute);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiState, setApiState] = useState<"checking" | "healthy" | "offline">("checking");
  const [loggingOut, setLoggingOut] = useState(false);

  const refreshUser = useCallback(async () => {
    if (isPublicRoute) {
      await Promise.resolve();
      setAuthLoading(false);
      return;
    }
    try {
      const me = await getMe();
      setUser(me);
    } catch {
      setUser(null);
      router.replace(`/login?next=${encodeURIComponent(pathname || "/")}`);
    } finally {
      setAuthLoading(false);
    }
  }, [isPublicRoute, pathname, router]);

  useEffect(() => {
    let active = true;
    (async () => {
      if (isPublicRoute) {
        await Promise.resolve();
        if (active) setAuthLoading(false);
        return;
      }
      await refreshUser();
    })();
    return () => {
      active = false;
    };
  }, [isPublicRoute, refreshUser]);

  useEffect(() => {
    if (isPublicRoute) return;
    let cancelled = false;
    getHealthStatus()
      .then((res) => {
        if (!cancelled) setApiState(res.status === "healthy" ? "healthy" : "offline");
      })
      .catch(() => {
        if (!cancelled) setApiState("offline");
      });
    return () => {
      cancelled = true;
    };
  }, [isPublicRoute]);

  async function handleLogout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      await logoutAccount();
    } catch {
      // Clear local state regardless
    } finally {
      setUser(null);
      setLoggingOut(false);
      router.replace("/login");
    }
  }

  if (isPublicRoute) {
    return (
      <AuthContext.Provider value={{ user, loading: false, refreshUser }}>
        {children}
      </AuthContext.Provider>
    );
  }

  if (authLoading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-zinc-50 text-zinc-600">
        <div className="flex items-center gap-2.5 rounded-xl border border-zinc-200 bg-white px-5 py-3 shadow-xs">
          <Loader2 className="h-4 w-4 animate-spin text-zinc-900" />
          <span className="text-xs font-medium text-zinc-700">Verifying workspace session...</span>
        </div>
      </div>
    );
  }

  function isActive(item: NavItem): boolean {
    if (item.matchPrefix) {
      return pathname === item.href || pathname.startsWith(`${item.href}/`);
    }
    return pathname === item.href;
  }

  function currentSectionTitle(): string {
    if (pathname === "/") return "Overview";
    if (pathname.startsWith("/leads/")) return "Lead Details";
    const all = [...PRIMARY_NAV, ...WORKSPACE_NAV];
    const match = all.find((i) => i.href === pathname);
    return match ? match.label : "Workspace";
  }

  function renderNavGroup(title: string, items: NavItem[]) {
    const visible = items.filter((item) => !item.roles || item.roles.includes(user!.role));
    if (visible.length === 0) return null;
    return (
      <div className="mt-5">
        <div className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
          {title}
        </div>
        <nav aria-label={title} className="mt-1.5 space-y-0.5">
          {visible.map((item) => {
            const Icon = item.icon;
            const active = isActive(item);
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-zinc-900 text-white shadow-xs"
                    : "text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-white" : "text-zinc-400"
                  }`}
                />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>
    );
  }

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white px-3 py-4">
      <div className="overflow-y-auto">
        <Link
          href="/"
          onClick={() => setMobileOpen(false)}
          className="flex items-center gap-2.5 rounded-lg px-2 py-1.5"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-zinc-900 text-white">
            <Layers className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold tracking-tight text-zinc-950">
              LEADFLOW AI
            </div>
            <div className="truncate text-[11px] text-zinc-500">
              {user.agency_name}
            </div>
          </div>
        </Link>

        {renderNavGroup("CRM", PRIMARY_NAV)}
        {renderNavGroup("Operations", WORKSPACE_NAV)}
      </div>

      <div className="space-y-2 border-t border-zinc-200 pt-3">
        <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-2">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-xs font-semibold text-zinc-900">
              {user.full_name}
            </span>
            <span className="rounded border border-zinc-200 bg-white px-1.5 py-0.5 text-[10px] font-semibold text-zinc-700">
              {user.role}
            </span>
          </div>
          <div className="mt-0.5 truncate text-[11px] text-zinc-500">{user.email}</div>
        </div>

        <div className="flex items-center justify-between rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs">
          <span className="text-zinc-500">API Status</span>
          <span className="inline-flex items-center gap-1.5 font-medium text-zinc-800">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                apiState === "healthy"
                  ? "bg-emerald-600"
                  : apiState === "checking"
                    ? "bg-amber-500"
                    : "bg-red-600"
              }`}
            />
            {apiState === "healthy" ? "Online" : apiState === "checking" ? "Checking" : "Offline"}
          </span>
        </div>

        <div className="flex items-center gap-1">
          <a
            href={`${API_BASE_URL}/docs`}
            target="_blank"
            rel="noreferrer"
            className="flex flex-1 items-center justify-between rounded-lg px-2.5 py-1.5 text-xs text-zinc-600 hover:bg-zinc-100 hover:text-zinc-950"
          >
            <span>API Docs</span>
            <ExternalLink className="h-3 w-3 text-zinc-400" />
          </a>

          <button
            type="button"
            disabled={loggingOut}
            onClick={handleLogout}
            className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-zinc-600 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span>Sign out</span>
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <AuthContext.Provider value={{ user, loading: false, refreshUser }}>
      <div className="flex min-h-screen bg-zinc-50 text-zinc-950">
        {/* Desktop Sidebar */}
        <aside className="hidden w-60 shrink-0 border-r border-zinc-200 bg-white lg:block">
          <div className="sticky top-0 h-screen">{sidebarContent}</div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div
              className="fixed inset-0 bg-zinc-950/35 backdrop-blur-xs"
              onClick={() => setMobileOpen(false)}
            />
            <aside className="relative z-10 w-64 border-r border-zinc-200 bg-white">
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                aria-label="Close navigation menu"
                className="absolute right-3 top-4 rounded-md p-1.5 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900"
              >
                <X className="h-4 w-4" />
              </button>
              {sidebarContent}
            </aside>
          </div>
        )}

        {/* Main Content Area */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-zinc-200 bg-white/90 px-4 backdrop-blur-md sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="rounded-lg border border-zinc-200 bg-white p-1.5 text-zinc-700 hover:bg-zinc-50 lg:hidden"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="flex items-center gap-2 text-xs text-zinc-500">
                <Link href="/" className="font-medium text-zinc-600 hover:text-zinc-950">
                  {user.agency_name}
                </Link>
                <span className="text-zinc-300">/</span>
                <span className="font-semibold text-zinc-950">{currentSectionTitle()}</span>
              </div>
            </div>

            <div className="flex items-center gap-2.5 text-xs">
              <span className="hidden rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-1 font-mono text-[11px] text-zinc-600 sm:inline-block">
                /{user.agency_slug}
              </span>
            </div>
          </header>

          <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
            {children}
          </main>
        </div>
      </div>
    </AuthContext.Provider>
  );
}
