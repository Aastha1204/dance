"use client";

import {
  AlertTriangle, Building2, CalendarDays, CheckCircle2, Clock, FolderKanban, GraduationCap, Lightbulb, ListChecks, Send, ShieldAlert, Users, Video,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Modal, PageHeader, Progress, Skeleton, Stat, StatusBadge, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { WhatsAppOutbox } from "@/components/whatsapp-outbox";
import { useApi } from "@/lib/hooks";
import type { BranchPerf, Insight } from "@/lib/types";
import { cn, fmtDate, fmtDateTime, label, timeAgo } from "@/lib/utils";

type Dash = {
  kpis: Record<string, number | string>;
  branch_performance: BranchPerf[];
  todays_events: { id: string; code: string; title: string; category: string; branch: string; venue: string | null; status: string; local_time: string; assigned: string[] }[];
  projects: { id: string; title: string; progress: number; status: string; branch: string; deadline: string | null; delayed: boolean }[];
  deadlines: {
    window_days: number;
    tasks: { id: string; title: string; deadline: string; assignee: string | null; branch: string | null; completion_pct: number; status: string }[];
    projects: { id: string; title: string; deadline: string; progress: number; branch: string }[];
    critical_projects: { id: string; title: string; deadline: string; progress: number; branch: string; delayed: boolean }[];
  };
  overdue: { total: number; tasks: { id: string; title: string; assignee: string | null; branch: string | null; days_overdue: number; project: string | null }[] };
  employee_activity: {
    date: string;
    submissions: { id: string; task: string; task_id: string; employee: string; completion_pct: number; status: string; has_video: boolean; submitted_at: string }[];
    not_submitted: { employee: string; open_tasks: number; branch: string | null }[];
  };
  pending_approvals: { total: number; submissions: { id: string; task: string; employee: string; completion_pct: number; has_video: boolean; submitted_at: string }[] };
  attendance_today: { records: number; present: number; late: number; absent: number; attendance_pct: number };
  attendance_trend: { date: string; present: number; late: number; absent: number }[];
  insights: Insight[];
  recent_activity: { id: string; at: string; actor: string | null; action: string; summary: string | null }[];
};

const SEV: Record<string, string> = { critical: "border-l-red-500", warning: "border-l-red-400", info: "border-l-neutral-400", success: "border-l-neutral-300" };

export function CommandCentre() {
  const { me } = useAuth();
  const { data: d, error, loading, reload } = useApi<Dash>("/analytics/dashboard");
  const [summary, setSummary] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const isOwner = me?.role === "owner";

  const openSummary = async () => {
    try {
      const r = await api<{ text: string }>("/ai/daily-summary");
      setSummary(r.text);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const sendSummary = async () => {
    setSending(true);
    try {
      const r = await api<Record<string, { owners_notified?: number; skipped?: string; error?: string }>>("/ai/daily-summary/send", { method: "POST" });
      const res = Object.values(r)[0] || {};
      if (res.skipped) return toast.warning("The daily summary automation is disabled in Settings.");
      if (res.error) return toast.error(res.error);
      toast.success(`In-app summary sent to ${res.owners_notified ?? 0} owner(s) (once per day).`);
      if (me?.integrations.whatsapp !== "live") toast.warning("WhatsApp is in SIMULATOR mode: the WhatsApp copy is logged under Notifications → Deliveries but NOT delivered to a phone.");
      else toast.info("WhatsApp copy queued - check Notifications → Deliveries for the delivery status.");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !d)
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          {Array.from({ length: 10 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <Skeleton className="h-72" />
      </div>
    );
  if (!d) return null;
  const k = d.kpis;

  return (
    <div className="space-y-5">
      {isOwner && <WhatsAppOutbox />}
      <PageHeader
        title={isOwner ? "Owner Command Centre" : "Operations Dashboard"}
        description={<>Live metrics from the database · updated {fmtDateTime(String(k.as_of))}</>}
        actions={
          <>
            <Button variant="secondary" onClick={reload} loading={loading}>
              Refresh
            </Button>
            <Button onClick={openSummary}>
              <Lightbulb className="h-4 w-4" /> Daily summary
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <Stat label="Branches" value={k.total_branches} icon={<Building2 className="h-4 w-4" />} href="/branches" />
        <Stat label="Employees" value={k.total_employees} icon={<Users className="h-4 w-4" />} href="/employees" />
        <Stat label="Active students" value={k.active_students} icon={<GraduationCap className="h-4 w-4" />} href="/students" />
        <Stat label="Active projects" value={k.active_projects} icon={<FolderKanban className="h-4 w-4" />} href="/projects" />
        <Stat label="Today's events" value={k.todays_events} icon={<CalendarDays className="h-4 w-4" />} href="/events" />
        <Stat label="Completed tasks" value={k.completed_tasks} icon={<CheckCircle2 className="h-4 w-4" />} tone="success" href="/tasks?status=approved" />
        <Stat label="Pending tasks" value={k.pending_tasks} icon={<ListChecks className="h-4 w-4" />} href="/tasks" />
        <Stat label="Overdue tasks" value={k.overdue_tasks} icon={<AlertTriangle className="h-4 w-4" />} tone={Number(k.overdue_tasks) ? "danger" : undefined} href="/tasks?status=overdue" />
        <Stat label="Pending approvals" value={k.pending_approvals} icon={<Clock className="h-4 w-4" />} tone={Number(k.pending_approvals) ? "warning" : undefined} href="/submissions?status=pending" />
        <Stat
          label="Attendance today"
          value={d.attendance_today.records ? `${d.attendance_today.attendance_pct}%` : "-"}
          hint={`${d.attendance_today.present + d.attendance_today.late} in · ${d.attendance_today.absent} absent`}
          icon={<GraduationCap className="h-4 w-4" />}
          href="/attendance"
        />
      </div>

      {/* AI insights */}
      <Card>
        <CardHeader title="AI operational insights" description="Generated by rules over live metrics - no fabricated numbers" action={<Link href="/ai-assistant" className="text-xs text-primary hover:underline">Ask the assistant →</Link>} />
        <CardBody className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {d.insights.length === 0 && <p className="text-sm text-muted">No issues detected right now.</p>}
          {d.insights.map((i, n) => (
            <Link key={n} href={i.link || "#"} className={cn("rounded-lg border border-border border-l-4 bg-surface-2 px-3 py-2 hover:border-primary/50", SEV[i.severity] || SEV.info)}>
              <p className="text-sm font-medium">{i.title}</p>
              <p className="text-xs text-muted">{i.detail}</p>
            </Link>
          ))}
        </CardBody>
      </Card>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Branch performance" description="Task completion and 30-day attendance by branch" />
          <CardBody>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={d.branch_performance}>
                  <CartesianGrid stroke="#e2dcf2" vertical={false} />
                  <XAxis dataKey="branch" stroke="#6b6684" fontSize={11} />
                  <YAxis stroke="#6b6684" fontSize={11} />
                  <Tooltip contentStyle={{ background: "#ffffff", border: "1px solid #e2dcf2", borderRadius: 8 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="completed_tasks" name="Completed" fill="#b9a7ea" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="pending_tasks" name="Pending" fill="#7c5cc4" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="overdue_tasks" name="Overdue" fill="#c2415b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <Table className="mt-3">
              <thead>
                <tr>
                  <Th>Branch</Th>
                  <Th>Manager</Th>
                  <Th className="text-right">Staff</Th>
                  <Th className="text-right">Students</Th>
                  <Th className="text-right">Projects</Th>
                  <Th className="text-right">Open / overdue</Th>
                  <Th>Completion</Th>
                  <Th className="text-right">Attendance</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {d.branch_performance.map((b) => (
                  <tr key={b.branch_id} className="hover:bg-surface-2/50">
                    <Td>
                      <Link href={`/branches/${b.branch_id}`} className="font-medium hover:text-primary">
                        {b.branch}
                      </Link>
                    </Td>
                    <Td className="text-muted">{b.manager || "-"}</Td>
                    <Td className="text-right tabular-nums">{b.employees}</Td>
                    <Td className="text-right tabular-nums">{b.active_students}</Td>
                    <Td className="text-right tabular-nums">{b.active_projects}</Td>
                    <Td className="text-right tabular-nums">
                      {b.pending_tasks} / <span className={b.overdue_tasks ? "text-danger" : ""}>{b.overdue_tasks}</span>
                    </Td>
                    <Td className="w-32">
                      <div className="flex items-center gap-2">
                        <Progress value={b.completion_rate} className="w-16" />
                        <span className="text-xs tabular-nums">{b.completion_rate}%</span>
                      </div>
                    </Td>
                    <Td className="text-right tabular-nums">{b.attendance_pct}%</Td>
                    <Td>
                      <StatusBadge status={b.status} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Today's events" action={<Link href="/events" className="text-xs text-primary hover:underline">Calendar →</Link>} />
          <CardBody className="space-y-2">
            {d.todays_events.length === 0 && <Empty title="No events today" />}
            {d.todays_events.map((e) => (
              <Link key={e.id} href={`/events/${e.id}`} className="block rounded-lg border border-border bg-surface-2 px-3 py-2 hover:border-primary/50">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-primary">{e.local_time}</span>
                  <StatusBadge status={e.status} />
                </div>
                <p className="mt-1 text-sm font-medium">{e.title}</p>
                <p className="text-xs text-muted">
                  {e.branch} · {e.venue || "-"} · {e.assigned.join(", ") || "Unassigned"}
                </p>
              </Link>
            ))}
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card>
          <CardHeader title="Pending approvals" description={`${d.pending_approvals.total} awaiting review`} action={<Link href="/submissions?status=pending" className="text-xs text-primary hover:underline">Review →</Link>} />
          <CardBody className="space-y-2">
            {d.pending_approvals.submissions.length === 0 && <Empty title="Nothing to approve" />}
            {d.pending_approvals.submissions.slice(0, 6).map((s) => (
              <Link key={s.id} href={`/submissions?open=${s.id}`} className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-surface-2">
                {s.has_video ? <Video className="h-4 w-4 text-primary" /> : <ListChecks className="h-4 w-4 text-muted" />}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">{s.task}</p>
                  <p className="text-xs text-muted">
                    {s.employee} · {s.completion_pct}% · {timeAgo(s.submitted_at)}
                  </p>
                </div>
              </Link>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Overdue tasks" description={`${d.overdue.total} overdue`} action={<Link href="/tasks?status=overdue" className="text-xs text-primary hover:underline">All →</Link>} />
          <CardBody className="space-y-2">
            {d.overdue.tasks.length === 0 && <Empty title="No overdue tasks" />}
            {d.overdue.tasks.slice(0, 6).map((t) => (
              <Link key={t.id} href={`/tasks/${t.id}`} className="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-surface-2">
                <ShieldAlert className="h-4 w-4 text-danger" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm">{t.title}</p>
                  <p className="text-xs text-muted">
                    {t.assignee || "Unassigned"} · {t.branch}
                  </p>
                </div>
                <Badge tone="danger">{t.days_overdue}d</Badge>
              </Link>
            ))}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title={`Deadlines - next ${d.deadlines.window_days} days`} />
          <CardBody className="space-y-2">
            {d.deadlines.tasks.length + d.deadlines.projects.length === 0 && <Empty title="No upcoming deadlines" />}
            {d.deadlines.projects.slice(0, 3).map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="block rounded-lg px-2 py-1.5 hover:bg-surface-2">
                <div className="flex justify-between text-sm">
                  <span className="truncate font-medium">{p.title}</span>
                  <span className="text-xs text-muted">{fmtDate(p.deadline)}</span>
                </div>
                <Progress value={p.progress} className="mt-1" />
              </Link>
            ))}
            {d.deadlines.tasks.slice(0, 5).map((t) => (
              <Link key={t.id} href={`/tasks/${t.id}`} className="flex justify-between gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                <span className="truncate">{t.title}</span>
                <span className="shrink-0 text-xs text-muted">{fmtDateTime(t.deadline)}</span>
              </Link>
            ))}
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Project progress" description="Weighted by approved task progress" action={<Link href="/projects" className="text-xs text-primary hover:underline">All projects →</Link>} />
          <CardBody className="grid gap-3 md:grid-cols-2">
            {d.projects
              .filter((p) => p.status !== "completed")
              .slice(0, 8)
              .map((p) => (
                <Link key={p.id} href={`/projects/${p.id}`} className="rounded-lg border border-border bg-surface-2 px-3 py-2 hover:border-primary/50">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium">{p.title}</span>
                    {p.delayed ? <Badge tone="danger">Delayed</Badge> : <StatusBadge status={p.status} />}
                  </div>
                  <div className="mt-2 flex items-center gap-2">
                    <Progress value={p.progress} tone={p.delayed ? "danger" : undefined} />
                    <span className="text-xs tabular-nums">{p.progress}%</span>
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {p.branch} · due {fmtDate(p.deadline)}
                  </p>
                </Link>
              ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Attendance trend" description="Last 14 days" />
          <CardBody>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={d.attendance_trend}>
                  <CartesianGrid stroke="#e2dcf2" vertical={false} />
                  <XAxis dataKey="date" stroke="#6b6684" fontSize={10} tickFormatter={(v: string) => v.slice(5)} />
                  <YAxis stroke="#6b6684" fontSize={10} />
                  <Tooltip contentStyle={{ background: "#ffffff", border: "1px solid #e2dcf2", borderRadius: 8 }} />
                  <Line dataKey="present" stroke="#b9a7ea" dot={false} strokeWidth={2} />
                  <Line dataKey="late" stroke="#d69a4a" dot={false} strokeWidth={2} />
                  <Line dataKey="absent" stroke="#c2415b" dot={false} strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card>
          <CardHeader title="Employee updates today" description={`${d.employee_activity.submissions.length} submitted`} />
          <CardBody className="space-y-1.5">
            {d.employee_activity.submissions.length === 0 && <Empty title="No submissions yet today" />}
            {d.employee_activity.submissions.slice(0, 8).map((s) => (
              <div key={s.id} className="flex items-center gap-2 text-sm">
                {s.has_video && <Video className="h-3.5 w-3.5 text-primary" />}
                <span className="font-medium">{s.employee}</span>
                <span className="truncate text-muted">{s.task}</span>
                <span className="ml-auto text-xs tabular-nums">{s.completion_pct}%</span>
                <StatusBadge status={s.status} />
              </div>
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="No update submitted today" description="Employees with open tasks" />
          <CardBody className="space-y-1.5">
            {d.employee_activity.not_submitted.length === 0 && <Empty title="Everyone has reported" />}
            {d.employee_activity.not_submitted.slice(0, 10).map((e) => (
              <div key={e.employee} className="flex justify-between text-sm">
                <span>{e.employee}</span>
                <span className="text-xs text-muted">
                  {e.branch} · {e.open_tasks} open
                </span>
              </div>
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Recent activity" />
          <CardBody className="max-h-80 space-y-2 overflow-y-auto">
            {d.recent_activity.length === 0 && <Empty title="No activity yet" />}
            {d.recent_activity.map((a) => (
              <div key={a.id} className="text-sm">
                <p>
                  <span className="font-medium">{a.actor || "System"}</span> <span className="text-muted">{label(a.action.split(".").pop())}</span> {a.summary}
                </p>
                <p className="text-xs text-muted">{timeAgo(a.at)}</p>
              </div>
            ))}
          </CardBody>
        </Card>
      </div>

      <Modal
        open={summary !== null}
        onClose={() => setSummary(null)}
        title="Daily operational summary"
        wide
        footer={
          isOwner && (
            <Button onClick={sendSummary} loading={sending}>
              <Send className="h-4 w-4" /> Send to my WhatsApp
            </Button>
          )
        }
      >
        <pre className="max-h-[60vh] overflow-y-auto whitespace-pre-wrap rounded-lg bg-surface-2 p-4 font-mono text-xs leading-relaxed">{summary}</pre>
        <p className="mt-2 text-xs text-muted">Built from live database queries. Message delivery depends on the WhatsApp integration mode shown in the sidebar.</p>
      </Modal>
    </div>
  );
}
