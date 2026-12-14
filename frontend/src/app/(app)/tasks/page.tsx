"use client";

import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";
import { TaskFormModal } from "@/components/task-form";
import { Avatar, Badge, Button, Card, Empty, ErrorBox, Input, PageHeader, Pager, Progress, Select, Skeleton, StatusBadge, Table, Tabs, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { MANAGERS, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page, Task } from "@/lib/types";
import { cn, fmtDateTime, label, TASK_STATUSES } from "@/lib/utils";

type Board = { columns: { status: string; tasks: Task[] }[]; total: number };

const COL_ACCENT: Record<string, string> = {
  not_started: "border-t-neutral-500",
  in_progress: "border-t-neutral-400",
  submitted: "border-t-red-500",
  under_review: "border-t-red-400",
  approved: "border-t-neutral-300",
  rejected: "border-t-red-500",
  overdue: "border-t-red-600",
};

function TasksInner() {
  const sp = useSearchParams();
  const { can, me } = useAuth();
  const [view, setView] = useState<"board" | "list">(sp.get("status") ? "list" : "board");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState(sp.get("status") || "");
  const [priority, setPriority] = useState("");
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const [dragging, setDragging] = useState<string | null>(null);

  const query = { q, priority, mine: mine || undefined, status: view === "list" ? status : undefined, page, page_size: 25 };
  const board = useApi<Board>(view === "board" ? "/tasks" : null, { ...query, view: "board", page: undefined, page_size: undefined });
  const list = useApi<Page<Task>>(view === "list" ? "/tasks" : null, query);
  const reload = () => (view === "board" ? board.reload() : list.reload());

  const move = async (taskId: string, to: string) => {
    const from = board.data?.columns.find((c) => c.tasks.some((t) => t.id === taskId));
    if (!from || from.status === to) return;
    // optimistic
    board.setData((d) => {
      if (!d) return d;
      const t = from.tasks.find((x) => x.id === taskId)!;
      return { ...d, columns: d.columns.map((c) => (c.status === from.status ? { ...c, tasks: c.tasks.filter((x) => x.id !== taskId) } : c.status === to ? { ...c, tasks: [{ ...t, status: to }, ...c.tasks] } : c)) };
    });
    try {
      await api(`/tasks/${taskId}`, { method: "PATCH", body: { status: to } });
      toast.success(`Moved to ${label(to)}`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      board.reload();
    }
  };

  const err = board.error || list.error;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Tasks"
        description={me?.role === "employee" ? "Your assigned tasks" : "Drag cards between columns to change status. Approval happens through submission review."}
        actions={
          can(...MANAGERS) && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> New task
            </Button>
          )
        }
      />
      <div className="flex flex-wrap items-center gap-2">
        <Tabs value={view} onChange={(v) => { setView(v); setPage(1); }} tabs={[{ value: "board", label: "Kanban" }, { value: "list", label: "List" }]} />
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
          <Input className="w-56 pl-8" placeholder="Search tasks…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        {view === "list" && (
          <Select className="w-40" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All statuses</option>
            {TASK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </Select>
        )}
        <Select className="w-36" value={priority} onChange={(e) => setPriority(e.target.value)}>
          <option value="">All priorities</option>
          {["low", "medium", "high", "critical"].map((p) => (
            <option key={p} value={p}>
              {label(p)}
            </option>
          ))}
        </Select>
        {me?.role !== "employee" && (
          <label className="flex items-center gap-2 text-sm text-muted">
            <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="accent-primary" /> Assigned to me
          </label>
        )}
      </div>
      <ErrorBox error={err} onRetry={reload} />

      {view === "board" &&
        (board.loading && !board.data ? (
          <Skeleton className="h-96" />
        ) : (
          <div className="flex gap-3 overflow-x-auto pb-3">
            {board.data?.columns.map((c) => (
              <div
                key={c.status}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => dragging && move(dragging, c.status)}
                className={cn("flex w-72 shrink-0 flex-col rounded-xl border border-border border-t-4 bg-surface", COL_ACCENT[c.status])}
              >
                <div className="flex items-center justify-between px-3 py-2">
                  <span className="text-sm font-semibold">{label(c.status)}</span>
                  <Badge>{c.tasks.length}</Badge>
                </div>
                <div className="flex max-h-[70vh] flex-1 flex-col gap-2 overflow-y-auto px-2 pb-2">
                  {c.tasks.length === 0 && <p className="py-6 text-center text-xs text-muted">Drop here</p>}
                  {c.tasks.map((t) => (
                    <div
                      key={t.id}
                      draggable
                      onDragStart={() => setDragging(t.id)}
                      onDragEnd={() => setDragging(null)}
                      className={cn("cursor-grab rounded-lg border border-border bg-surface-2 p-2.5 hover:border-primary/50 active:cursor-grabbing", dragging === t.id && "opacity-50")}
                    >
                      <Link href={`/tasks/${t.id}`} className="text-sm font-medium leading-snug hover:text-primary">
                        {t.title}
                      </Link>
                      <p className="mt-0.5 truncate text-xs text-muted">{t.project?.title || t.branch?.name}</p>
                      <div className="mt-2 flex items-center gap-2">
                        <Progress value={t.approved_pct} className="flex-1" />
                        <span className="text-[11px] tabular-nums text-muted">{t.approved_pct}%</span>
                      </div>
                      <div className="mt-2 flex items-center justify-between">
                        <span className={cn("text-[11px]", t.status === "overdue" ? "text-danger" : "text-muted")}>{t.deadline ? fmtDateTime(t.deadline) : "No deadline"}</span>
                        <div className="flex items-center gap-1">
                          <Badge tone={t.priority === "critical" ? "danger" : t.priority === "high" ? "warning" : "default"}>{t.priority}</Badge>
                          {t.assignee && <Avatar name={t.assignee.name} className="h-5 w-5 text-[9px]" />}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}

      {view === "list" && (
        <Card>
          {list.loading && !list.data ? (
            <Skeleton className="m-4 h-64" />
          ) : list.data && list.data.items.length === 0 ? (
            <Empty title="No tasks match these filters" />
          ) : (
            <>
              <Table>
                <thead>
                  <tr>
                    <Th>Task</Th>
                    <Th>Project</Th>
                    <Th>Branch</Th>
                    <Th>Assignee</Th>
                    <Th>Deadline</Th>
                    <Th>Progress</Th>
                    <Th>Priority</Th>
                    <Th>Status</Th>
                  </tr>
                </thead>
                <tbody>
                  {list.data?.items.map((t) => (
                    <tr key={t.id} className="hover:bg-surface-2/50">
                      <Td>
                        <Link href={`/tasks/${t.id}`} className="font-medium hover:text-primary">
                          {t.title}
                        </Link>
                      </Td>
                      <Td className="text-muted">{t.project?.title || "-"}</Td>
                      <Td className="text-muted">{t.branch?.name}</Td>
                      <Td>{t.assignee?.name || <span className="text-muted">Unassigned</span>}</Td>
                      <Td className={cn("whitespace-nowrap", t.status === "overdue" && "text-danger")}>{fmtDateTime(t.deadline)}</Td>
                      <Td className="w-28">
                        <Progress value={t.approved_pct} />
                        <span className="text-[11px] text-muted">
                          {t.approved_pct}% approved · {t.completion_pct}% reported
                        </span>
                      </Td>
                      <Td>
                        <StatusBadge status={t.priority} />
                      </Td>
                      <Td>
                        <StatusBadge status={t.status} />
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              {list.data && <Pager page={page} pageSize={25} total={list.data.total} onPage={setPage} />}
            </>
          )}
        </Card>
      )}
      <TaskFormModal open={creating} onClose={() => setCreating(false)} onDone={reload} />
    </div>
  );
}

export default function TasksPage() {
  return (
    <Suspense>
      <TasksInner />
    </Suspense>
  );
}
