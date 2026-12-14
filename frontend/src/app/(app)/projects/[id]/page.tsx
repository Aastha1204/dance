"use client";

import { ArrowLeft, CheckCircle2, Circle, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { TaskFormModal, useLookups } from "@/components/task-form";
import { Avatar, Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Input, Progress, Select, Skeleton, StatusBadge, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Project, Task } from "@/lib/types";
import { fmtDate, fmtDateTime, inr, label } from "@/lib/utils";

type PD = Omit<Project, "members"> & {
  members: { id: string; name: string; role: string; job_title: string | null }[];
  milestones: { id: string; title: string; due_date: string | null; status: string }[];
  tasks: Task[];
  can_edit: boolean;
};

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: p, error, loading, reload } = useApi<PD>(`/projects/${id}`);
  const { data: lk } = useLookups();
  const [newTask, setNewTask] = useState(false);
  const [ms, setMs] = useState({ title: "", due_date: "" });
  const [member, setMember] = useState("");

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !p) return <Skeleton className="h-96" />;
  if (!p) return null;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast.success(ok);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const byStatus = p.tasks.reduce<Record<string, number>>((a, t) => ({ ...a, [t.status]: (a[t.status] || 0) + 1 }), {});

  return (
    <div className="space-y-5">
      <Link href="/projects" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Projects
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold">{p.title}</h1>
            {p.delayed && <Badge tone="danger">Delayed</Badge>}
          </div>
          <p className="mt-1 text-sm text-muted">
            {label(p.category)} · {p.branch?.name} {p.department ? `· ${p.department.name}` : ""} {p.client ? `· Client: ${p.client.name}` : ""}
          </p>
        </div>
        {p.can_edit && (
          <div className="flex items-center gap-2">
            <Select value={p.status} onChange={(e) => run(() => api(`/projects/${p.id}`, { method: "PATCH", body: { status: e.target.value } }), "Status updated")} className="w-36">
              {["planning", "active", "on_hold", "completed", "cancelled"].map((s) => (
                <option key={s} value={s}>
                  {label(s)}
                </option>
              ))}
            </Select>
            <Button onClick={() => setNewTask(true)}>
              <Plus className="h-4 w-4" /> Add task
            </Button>
            <Button
              variant="danger"
              size="icon"
              title="Archive project"
              onClick={() => confirm("Archive this project and hide it from lists?") && run(async () => { await api(`/projects/${p.id}`, { method: "DELETE" }); router.push("/projects"); }, "Project archived")}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        )}
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <Card className="p-4 md:col-span-2">
          <p className="text-xs text-muted">Overall progress (approved work, weighted)</p>
          <div className="mt-2 flex items-center gap-3">
            <Progress value={p.progress} tone={p.delayed ? "danger" : undefined} className="h-2.5" />
            <span className="text-2xl font-semibold tabular-nums">{p.progress}%</span>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {Object.entries(byStatus).map(([s, n]) => (
              <span key={s} className="flex items-center gap-1">
                <StatusBadge status={s} />
                <span className="text-xs text-muted">{n}</span>
              </span>
            ))}
          </div>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-muted">Deadline</p>
          <p className="mt-1 text-lg font-semibold">{fmtDate(p.deadline)}</p>
          <p className="text-xs text-muted">Start {fmtDate(p.start_date)}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-muted">Budget</p>
          <p className="mt-1 text-lg font-semibold">{inr(p.budget)}</p>
          <p className="text-xs text-muted">Manager: {p.manager?.name || "-"}</p>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title={`Tasks (${p.tasks.length})`} />
          {p.tasks.length === 0 ? (
            <Empty title="No tasks yet" description="Break the project into tasks and assign them to dancers." />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>Task</Th>
                  <Th>Assignee</Th>
                  <Th>Deadline</Th>
                  <Th className="text-right">Weight</Th>
                  <Th>Approved</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {p.tasks.map((t) => (
                  <tr key={t.id} className="hover:bg-surface-2/50">
                    <Td>
                      <Link href={`/tasks/${t.id}`} className="font-medium hover:text-primary">
                        {t.title}
                      </Link>
                    </Td>
                    <Td>{t.assignee?.name || <span className="text-muted">-</span>}</Td>
                    <Td className="whitespace-nowrap text-muted">{fmtDateTime(t.deadline)}</Td>
                    <Td className="text-right tabular-nums">{t.weight}</Td>
                    <Td className="w-28">
                      <div className="flex items-center gap-2">
                        <Progress value={t.approved_pct} />
                        <span className="text-xs tabular-nums">{t.approved_pct}%</span>
                      </div>
                    </Td>
                    <Td>
                      <StatusBadge status={t.status} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader title="Milestones" />
            <CardBody className="space-y-2">
              {p.milestones.length === 0 && <p className="text-sm text-muted">No milestones.</p>}
              {p.milestones.map((m) => (
                <button
                  key={m.id}
                  disabled={!p.can_edit}
                  onClick={() =>
                    run(() => api(`/projects/${p.id}/milestones/${m.id}`, { method: "PATCH", body: { title: m.title, due_date: m.due_date, status: m.status === "done" ? "pending" : "done" } }), "Milestone updated")
                  }
                  className="flex w-full cursor-pointer items-center gap-2 rounded px-1 py-1 text-left text-sm hover:bg-surface-2 disabled:cursor-default"
                >
                  {m.status === "done" ? <CheckCircle2 className="h-4 w-4 text-fg" /> : <Circle className="h-4 w-4 text-muted" />}
                  <span className={m.status === "done" ? "text-muted line-through" : ""}>{m.title}</span>
                  <span className="ml-auto text-xs text-muted">{fmtDate(m.due_date)}</span>
                </button>
              ))}
              {p.can_edit && (
                <div className="flex gap-2 pt-2">
                  <Input placeholder="New milestone" value={ms.title} onChange={(e) => setMs({ ...ms, title: e.target.value })} />
                  <Input type="date" className="w-36" value={ms.due_date} onChange={(e) => setMs({ ...ms, due_date: e.target.value })} />
                  <Button
                    size="icon"
                    disabled={ms.title.length < 2}
                    onClick={() => run(async () => { await api(`/projects/${p.id}/milestones`, { body: { title: ms.title, due_date: ms.due_date || null } }); setMs({ title: "", due_date: "" }); }, "Milestone added")}
                  >
                    <Plus className="h-4 w-4" />
                  </Button>
                </div>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title={`Team (${p.members.length})`} />
            <CardBody className="space-y-2">
              {p.members.map((m) => (
                <div key={m.id} className="flex items-center gap-2 text-sm">
                  <Avatar name={m.name} className="h-6 w-6 text-[10px]" />
                  <span>{m.name}</span>
                  <span className="text-xs text-muted">{m.job_title}</span>
                  <Badge className="ml-auto">{m.role}</Badge>
                  {p.can_edit && m.role !== "manager" && (
                    <button className="text-muted hover:text-danger" title="Remove" onClick={() => run(() => api(`/projects/${p.id}/members/${m.id}`, { method: "DELETE" }), "Member removed")}>
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              ))}
              {p.can_edit && (
                <div className="flex gap-2 pt-2">
                  <Select value={member} onChange={(e) => setMember(e.target.value)}>
                    <option value="">Add team member…</option>
                    {lk?.people
                      .filter((x) => x.branch_id === p.branch?.id && !p.members.some((m) => m.id === x.id))
                      .map((x) => (
                        <option key={x.id} value={x.id}>
                          {x.name}
                        </option>
                      ))}
                  </Select>
                  <Button size="icon" disabled={!member} onClick={() => run(async () => { await api(`/projects/${p.id}/members`, { body: { profile_id: member } }); setMember(""); }, "Member added")}>
                    <Plus className="h-4 w-4" />
                  </Button>
                </div>
              )}
            </CardBody>
          </Card>
          {p.description && (
            <Card>
              <CardHeader title="Description" />
              <CardBody className="whitespace-pre-wrap text-sm">{p.description}</CardBody>
            </Card>
          )}
        </div>
      </div>
      <TaskFormModal open={newTask} onClose={() => setNewTask(false)} onDone={reload} projectId={p.id} />
    </div>
  );
}
