import * as React from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  Bot,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Moon,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sun,
  Users,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/hooks/useAuth";
import { useConnectionStatus } from "@/hooks/useConnectionStatus";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/agents", label: "Agents", icon: Bot },
  { to: "/rules", label: "Rules & Policies", icon: ShieldCheck },
  { to: "/audit", label: "Audit Logs", icon: ClipboardList },
  { to: "/violations", label: "Violations", icon: ShieldAlert },
  { to: "/sessions", label: "Sessions", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

function useTheme() {
  const [dark, setDark] = React.useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    const stored = localStorage.getItem("agent_waf_theme");
    if (stored) return stored === "dark";
    return window.matchMedia("(prefers-color-scheme: dark)").matches;
  });

  React.useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("agent_waf_theme", dark ? "dark" : "light");
  }, [dark]);

  return { dark, toggle: () => setDark((d) => !d) };
}

export function AppLayout() {
  const { user, logout } = useAuth();
  const connected = useConnectionStatus();
  const { dark, toggle } = useTheme();
  const [menuOpen, setMenuOpen] = React.useState(false);

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="hidden w-64 shrink-0 border-r border-border bg-card md:flex md:flex-col">
        <div className="flex items-center gap-2 px-5 py-5">
          <ShieldCheck className="h-6 w-6 text-primary" />
          <div>
            <p className="text-sm font-semibold leading-none">Agent WAF</p>
            <p className="text-xs text-muted-foreground">Security Console</p>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  isActive
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-accent hover:text-foreground"
                )
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-border px-5 py-4 text-xs text-muted-foreground">
          Agent WAF v1.0
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b border-border bg-card px-4">
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "h-2 w-2 rounded-full",
                connected ? "bg-[var(--viz-good)]" : "bg-[var(--viz-critical)]"
              )}
              aria-hidden
            />
            <span className="text-xs font-medium text-muted-foreground">
              {connected ? "Live" : "Disconnected"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={toggle}
              className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground"
              aria-label="Toggle theme"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <div className="relative">
              <button
                onClick={() => setMenuOpen((o) => !o)}
                className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium hover:bg-accent"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                  {(user?.username || user?.email || "?").slice(0, 1).toUpperCase()}
                </span>
                <span className="hidden sm:inline">{user?.username ?? "Account"}</span>
              </button>
              {menuOpen && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setMenuOpen(false)} />
                  <div className="absolute right-0 z-20 mt-2 w-48 rounded-md border border-border bg-card p-1 shadow-lg">
                    <div className="px-3 py-2 text-xs text-muted-foreground">
                      Signed in as
                      <div className="truncate text-sm font-medium text-foreground">
                        {user?.email || user?.username}
                      </div>
                    </div>
                    <button
                      onClick={logout}
                      className="flex w-full items-center gap-2 rounded-sm px-3 py-2 text-sm text-destructive hover:bg-accent"
                    >
                      <LogOut className="h-4 w-4" />
                      Log out
                    </button>
                  </div>
                </>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
