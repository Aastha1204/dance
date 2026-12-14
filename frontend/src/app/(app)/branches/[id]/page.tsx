"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, CardBody, CardHeader, ErrorBox, Progress, Skeleton, Stat, StatusBadge, Table, Td, Th } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { Batch, BranchPerf, EventItem } from "@/lib/types";
import { fmtDate, fmtDateTime, label, ROLE_LABEL } from "@/lib/utils";

type BD = {
  branch: { id: string; name: string; code: string; city: string | null; address: string | null; phone: string | null; email: string | null; status: string; manager: { id: string; name: string } | null };
  stats: BranchPerf;
  departments: { id: string; name: string; category: string; head: { id: string; name: string } | null }[];
  employees: { id: string; full_name: string; email: string; role: string; job_title: string | null; phone: string | null; is_active: boolean }[];
  studios: { id: string; name: string; capacity: number; status: string }[];
  projects: { id: string; title: string; status: string; progress: number; deadline: string | null; delayed: boolean; department: string | null }[];
  upcoming_events: EventItem[];
  batches: Batch[];
  active_students: number;
  attendance_30d: { attendance_pct: number; daily: { date: string; present: number; late: number; absent: number }[] };
};

export default function BranchDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: d, error, loading, reload } = useApi<BD>(`/branches/${id}`);
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !d) return <Skeleton className="h-96" />;
  if (!d) return null;
  const b = d.branch;
  return (
    <div className="space-y-5">
      <Link href="/branches" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Branches
      </Link>
      <div>
        <div className="flex items-center gap-2">
          <h1 className="text-xl font-semibold">{b.name}</h1>
          <Badge>{b.code}</Badge>
          <StatusBadge status={d.stats.status} />
        </div>
        <p className="text-sm text-muted">
          {b.address || b.city || "-"} · {b.phone || "-"} · Manager: {b.manager?.name || "unassigned"}
        </p>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <Stat label="Employees" value={d.stats.employees} />
        <Stat label="Active students" value={d.active_students} />
        <Stat label="Active projects" value={d.stats.active_projects} />
        <Stat label="Pending tasks" value={d.stats.pending_tasks} />
        <Stat label="Overdue tasks" value={d.stats.overdue_tasks} tone={d.stats.overdue_tasks ? "danger" : undefined} />
        <Stat label="Attendance 30d" value={`${d.attendance_30d.attendance_pct}%`} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="Attendance - last 30 days" />
          <CardBody className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d.attendance_30d.daily}>
                <CartesianGrid stroke="#e2dcf2" vertical={false} />
                <XAxis dataKey="date" stroke="#6b6684" fontSize={10} tickFormatter={(v: string) => v.slice(8)} />
                <YAxis stroke="#6b6684" fontSize={10} />
                <Tooltip contentStyle={{ background: "#ffffff", border: "1px solid #e2dcf2", borderRadius: 8 }} />
                <Bar dataKey="present" stackId="a" fill="#b9a7ea" />
                <Bar dataKey="late" stackId="a" fill="#d69a4a" />
                <Bar dataKey="absent" stackId="a" fill="#c2415b" />
              </BarChart>
            </ResponsiveContainer>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Projects" />
          <CardBody className="space-y-3">
            {d.projects.map((p) => (
              <Link key={p.id} href={`/projects/${p.id}`} className="block">
                <div className="flex justify-between text-sm">
                  <span className="font-medium hover:text-primary">{p.title}</span>
                  {p.delayed ? <Badge tone="danger">Delayed</Badge> : <StatusBadge status={p.status} />}
                </div>
                <div className="mt-1 flex items-center gap-2">
                  <Progress value={p.progress} />
                  <span className="w-12 text-right text-xs tabular-nums">{p.progress}%</span>
                </div>
                <p className="text-xs text-muted">
                  {p.department} · due {fmtDate(p.deadline)}
                </p>
              </Link>
            ))}
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <CardHeader title={`Departments (${d.departments.length})`} />
          <CardBody className="space-y-1.5 text-sm">
            {d.departments.map((x) => (
              <div key={x.id} className="flex justify-between">
                <span>{x.name}</span>
                <span className="text-xs text-muted">{x.head?.name || "No head"}</span>
              </div>
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Upcoming events" />
          <CardBody className="space-y-1.5">
            {d.upcoming_events.slice(0, 8).map((e) => (
              <Link key={e.id} href={`/events/${e.id}`} className="block text-sm hover:text-primary">
                {e.title} <span className="text-xs text-muted">· {fmtDateTime(e.start_at)}</span>
              </Link>
            ))}
            {d.upcoming_events.length === 0 && <p className="text-sm text-muted">None scheduled.</p>}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Studios & batches" />
          <CardBody className="space-y-1.5 text-sm">
            {d.studios.map((s) => (
              <div key={s.id} className="flex justify-between">
                <span>{s.name}</span>
                <StatusBadge status={s.status} />
              </div>
            ))}
            <div className="my-2 border-t border-border" />
            {d.batches.map((x) => (
              <div key={x.id} className="flex justify-between text-xs">
                <span>{x.name}</span>
                <span className="text-muted">
                  {x.start_time}-{x.end_time}
                </span>
              </div>
            ))}
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title={`Team (${d.employees.length})`} />
        <Table>
          <thead>
            <tr>
              <Th>Name</Th>
              <Th>Role</Th>
              <Th>Title</Th>
              <Th>Email</Th>
              <Th>Phone</Th>
            </tr>
          </thead>
          <tbody>
            {d.employees.map((e) => (
              <tr key={e.id} className={e.is_active ? "" : "opacity-50"}>
                <Td className="font-medium">{e.full_name}</Td>
                <Td>{ROLE_LABEL[e.role] || label(e.role)}</Td>
                <Td className="text-muted">{e.job_title || "-"}</Td>
                <Td className="text-muted">{e.email}</Td>
                <Td className="text-muted">{e.phone || "-"}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}
