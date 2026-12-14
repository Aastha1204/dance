"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { useLookups } from "@/components/task-form";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Pager, Progress, Select, Skeleton, StatusBadge, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { MANAGERS, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page, Project } from "@/lib/types";
import { fmtDate, inr, label } from "@/lib/utils";

const CATS = ["wedding", "dance_shoot", "movie", "dance_classes", "corporate_event", "custom"];
const STATUSES = ["planning", "active", "on_hold", "completed", "cancelled"];

const schema = z.object({
  title: z.string().min(2, "Title is required").max(200),
  category: z.enum(["wedding", "dance_shoot", "movie", "dance_classes", "corporate_event", "custom"]),
  description: z.string().optional(),
  branch_id: z.string().uuid("Choose a branch"),
  department_id: z.string().optional(),
  manager_id: z.string().optional(),
  client_name: z.string().optional(),
  client_phone: z.string().optional(),
  start_date: z.string().optional(),
  deadline: z.string().optional(),
  budget: z.string().optional(),
  milestone: z.string().optional(),
});
type F = z.infer<typeof schema>;

function NewProject({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const { data: lk } = useLookups();
  const { register, handleSubmit, watch, formState, reset } = useForm<F>({ resolver: zodResolver(schema), defaultValues: { category: "wedding" } });
  const bid = watch("branch_id");
  const did = watch("department_id");
  const onSubmit = async (v: F) => {
    try {
      const p = await api<{ id: string }>("/projects", {
        body: {
          title: v.title,
          category: v.category,
          description: v.description || null,
          branch_id: v.branch_id,
          department_id: v.department_id || null,
          manager_id: v.manager_id || null,
          start_date: v.start_date || null,
          deadline: v.deadline || null,
          budget: v.budget ? Number(v.budget) : null,
          client: v.client_name ? { name: v.client_name, phone: v.client_phone || null } : null,
          milestones: v.milestone ? [{ title: v.milestone, due_date: v.deadline || null }] : [],
        },
      });
      toast.success("Project created - department head notified");
      reset();
      onDone();
      onClose();
      window.location.href = `/projects/${p.id}`;
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <Modal open={open} onClose={onClose} title="New project" wide>
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4 md:grid-cols-2">
        <Field label="Title" error={formState.errors.title?.message} className="md:col-span-2">
          <Input {...register("title")} placeholder="e.g. Sharma Wedding Choreography" />
        </Field>
        <Field label="Category">
          <Select {...register("category")}>
            {CATS.map((c) => (
              <option key={c} value={c}>
                {label(c)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Branch" error={formState.errors.branch_id?.message}>
          <Select {...register("branch_id")}>
            <option value="">Select…</option>
            {lk?.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Department">
          <Select {...register("department_id")}>
            <option value="">None</option>
            {lk?.departments
              .filter((d) => d.branch_id === bid)
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
          </Select>
        </Field>
        <Field label="Project manager" hint="Defaults to you">
          <Select {...register("manager_id")}>
            <option value="">Me</option>
            {lk?.people
              .filter((p) => p.branch_id === bid && ["department_head", "branch_manager"].includes(p.role) && (!did || p.role !== "department_head" || p.department_id === did))
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({label(p.role)})
                </option>
              ))}
          </Select>
        </Field>
        <Field label="Client name">
          <Input {...register("client_name")} placeholder="Optional" />
        </Field>
        <Field label="Client phone">
          <Input {...register("client_phone")} placeholder="+91…" />
        </Field>
        <Field label="Start date">
          <Input type="date" {...register("start_date")} />
        </Field>
        <Field label="Deadline">
          <Input type="date" {...register("deadline")} />
        </Field>
        <Field label="Budget (INR)">
          <Input type="number" min={0} {...register("budget")} />
        </Field>
        <Field label="First milestone">
          <Input {...register("milestone")} placeholder="Optional" />
        </Field>
        <Field label="Description" className="md:col-span-2">
          <Textarea rows={2} {...register("description")} />
        </Field>
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={formState.isSubmitting}>
            Create project
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function ProjectsPage() {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useApi<Page<Project>>("/projects", { q, status, category, page, page_size: 24 });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Projects"
        description="Progress is the weighted mean of approved task progress"
        actions={
          can(...MANAGERS) && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> New project
            </Button>
          )
        }
      />
      <div className="flex flex-wrap gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
          <Input className="w-56 pl-8" placeholder="Search…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <Select className="w-40" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </Select>
        <Select className="w-44" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
          <option value="">All categories</option>
          {CATS.map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </Select>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? (
        <Skeleton className="h-64" />
      ) : data?.items.length === 0 ? (
        <Card>
          <Empty title="No projects found" />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data?.items.map((p) => (
            <Link key={p.id} href={`/projects/${p.id}`}>
              <Card className="h-full p-4 transition-colors hover:border-primary/50">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{p.title}</p>
                    <p className="text-xs text-muted">
                      {label(p.category)} · {p.branch?.name} {p.department ? `· ${p.department.name}` : ""}
                    </p>
                  </div>
                  {p.delayed ? <Badge tone="danger">Delayed</Badge> : <StatusBadge status={p.status} />}
                </div>
                <div className="mt-3 flex items-center gap-2">
                  <Progress value={p.progress} tone={p.delayed ? "danger" : undefined} />
                  <span className="text-sm tabular-nums">{p.progress}%</span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <p className="text-muted">Deadline</p>
                    <p>{fmtDate(p.deadline)}</p>
                  </div>
                  <div>
                    <p className="text-muted">Manager</p>
                    <p className="truncate">{p.manager?.name || "-"}</p>
                  </div>
                  <div>
                    <p className="text-muted">Budget</p>
                    <p>{inr(p.budget)}</p>
                  </div>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      {data && data.total > 24 && <Pager page={page} pageSize={24} total={data.total} onPage={setPage} />}
      <NewProject open={creating} onClose={() => setCreating(false)} onDone={reload} />
    </div>
  );
}
