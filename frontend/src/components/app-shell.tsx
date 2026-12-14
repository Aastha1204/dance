"use client";

import {
  BarChart3, Bell, Bot, Building2, CalendarDays, ClipboardCheck, DoorOpen, FolderKanban, GraduationCap, LayoutDashboard, ListChecks,
  LogOut, Menu, QrCode, Settings, Users, UsersRound, Video, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Logo3D } from "@/components/scene-3d";
import { VoiceCommand } from "@/components/voice-command";
import { Avatar, Badge, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Role } from "@/lib/types";
import { cn, ROLE_LABEL } from "@/lib/utils";

type NavItem = { href: string; label: string; icon: React.ComponentType<{ className?: string }>; roles?: Role[] };

const ALL: Role[] = ["owner", "branch_manager", "department_head", "employee", "receptionist"];
const MGR: Role[] = ["owner", "branch_manager", "department_head"];
const DESK: Role[] = ["owner", "branch_manager", "receptionist"];

// The everyday pages are always visible; everything else sits under "More".
const MAIN: NavItem[] = [
  { href: "/dashboard", label: "Home", icon: LayoutDashboard, roles: ALL },
  { href: "/calendar", label: "Calendar", icon: CalendarDays, roles: ALL },
  { href: "/tasks", label: "Tasks", icon: ListChecks, roles: ["owner", "branch_manager", "department_head", "employee"] },
  { href: "/notifications", label: "Notifications", icon: Bell, roles: ALL },
  { href: "/settings", label: "Settings", icon: Settings, roles: ALL },
];

const MORE: NavItem[] = [
  { href: "/overview", label: "Business overview", icon: BarChart3, roles: MGR },
  { href: "/events", label: "All events", icon: CalendarDays, roles: ALL },
  { href: "/students", label: "Students", icon: GraduationCap, roles: DESK },
  { href: "/attendance", label: "Attendance", icon: QrCode, roles: DESK },
  { href: "/batches", label: "Batches", icon: ClipboardCheck, roles: DESK },
  { href: "/studios", label: "Studios", icon: DoorOpen, roles: ALL },
  { href: "/projects", label: "Projects", icon: FolderKanban, roles: ["owner", "branch_manager", "department_head", "employee"] },
  { href: "/submissions", label: "Submissions", icon: Video, roles: ["owner", "branch_manager", "department_head", "employee"] },
  { href: "/employees", label: "Employees", icon: Users, roles: MGR },
  { href: "/departments", label: "Departments", icon: UsersRound, roles: MGR },
  { href: "/branches", label: "Branches", icon: Building2, roles: ["owner", "branch_manager"] },
  { href: "/analytics", label: "Analytics", icon: BarChart3, roles: ["owner", "branch_manager", "department_head", "receptionist"] },
  { href: "/ai-assistant", label: "AI Assistant", icon: Bot, roles: ALL },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { me, branch, setBranch, logout } = useAuth();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const lastUnread = useRef<number | null>(null);

  useEffect(() => {
    let alive = true;
    const tick = () =>
      api<{ unread: number }>("/notifications/unread-count", { noBranch: true })
        .then((r) => {
          if (!alive) return;
          if (lastUnread.current !== null && r.unread > lastUnread.current && typeof Notification !== "undefined" && Notification.permission === "granted") {
            new Notification("Piyush Academy", { body: `${r.unread - lastUnread.current} new notification(s)` });
          }
          lastUnread.current = r.unread;
          setUnread(r.unread);
        })
        .catch(() => null);
    tick();
    const t = setInterval(tick, 30000);
    window.addEventListener("df:refresh", tick);
    return () => {
      alive = false;
      clearInterval(t);
      window.removeEventListener("df:refresh", tick);
    };
  }, []);

  useEffect(() => {
    setOpen(false);
  }, [path]);

  if (!me) return null;
  const role = me.role;
  const showSwitcher = role === "owner" || me.branches.length > 1;

  const isActive = (href: string) => path === href || path.startsWith(href + "/");
  const link = (i: NavItem) => (
    <Link
      key={i.href}
      href={i.href}
      className={cn("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors", isActive(i.href) ? "bg-primary/15 font-medium text-primary" : "text-muted hover:bg-surface-2 hover:text-fg")}
    >
      <i.icon className={cn("h-4 w-4", isActive(i.href) && "text-primary")} />
      <span className="flex-1">{i.label}</span>
      {i.href === "/notifications" && unread > 0 && <Badge tone="primary">{unread > 99 ? "99+" : unread}</Badge>}
    </Link>
  );
  const allowed = (items: NavItem[]) => items.filter((i) => !i.roles || i.roles.includes(role));
  const more = allowed(MORE);
  const nav = (
    <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
      {allowed(MAIN).map(link)}
      <details key={more.some((i) => isActive(i.href)) ? "open" : "closed"} open={more.some((i) => isActive(i.href))} className="pt-3">
        <summary className="cursor-pointer rounded-lg px-3 py-2 text-xs text-muted hover:text-fg">More</summary>
        <div className="space-y-1">{more.map(link)}</div>
      </details>
    </nav>
  );

  const integ = me.integrations;
  return (
    <div className="relative flex min-h-screen overflow-x-clip">
      {/* Sidebar */}
      <aside className={cn("fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-border bg-surface/90 backdrop-blur transition-transform lg:translate-x-0", open ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-14 items-center gap-2 border-b border-border px-4">
          <Logo3D size={36} />
          <div className="min-w-0">
            <p className="text-sm font-semibold leading-tight tracking-wide">PIYUSH ACADEMY</p>
            <p className="truncate text-[11px] text-muted">Piyush Dance Classes</p>
          </div>
          <button className="ml-auto lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu">
            <X className="h-4 w-4" />
          </button>
        </div>
        {nav}
        <div className="border-t border-border p-3 text-[11px] text-muted">
          <p>
            {me.app_env !== "production" && `${me.app_env === "demo" ? "Demo" : me.app_env} mode · `}WhatsApp: {integ.whatsapp}
          </p>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="relative z-10 flex min-w-0 flex-1 flex-col lg:pl-60">
        {/* Topbar */}
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-bg/85 px-4 backdrop-blur">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          {showSwitcher ? (
            <Select aria-label="Branch" value={branch} onChange={(e) => setBranch(e.target.value)} className="h-8 w-48 text-xs">
              <option value="">{role === "owner" ? "All branches" : "All my branches"}</option>
              {me.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          ) : (
            <span className="text-xs text-muted">{me.branches[0]?.name ?? ""}</span>
          )}
          <div className="ml-auto flex items-center gap-3">
            <Link href="/notifications" className="relative rounded-lg p-1.5 text-muted hover:bg-surface-2 hover:text-fg" aria-label={`${unread} unread notifications`}>
              <Bell className="h-5 w-5" />
              {unread > 0 && <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-semibold text-white">{unread > 99 ? "99+" : unread}</span>}
            </Link>
            <div className="flex items-center gap-2">
              <Avatar name={me.user.full_name} />
              <div className="hidden text-right sm:block">
                <p className="text-xs font-medium leading-tight">{me.user.full_name}</p>
                <p className="text-[11px] text-muted">{ROLE_LABEL[role]}</p>
              </div>
            </div>
            <button onClick={logout} className="rounded-lg p-1.5 text-muted hover:bg-surface-2 hover:text-fg" aria-label="Sign out" title="Sign out">
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>
        <main className="stage-3d flex-1 p-4 md:p-6">
          <div key={path} className="page-enter">
            {children}
          </div>
        </main>
      </div>
      {(role === "owner" || role === "branch_manager" || role === "department_head") && <VoiceCommand />}
    </div>
  );
}
