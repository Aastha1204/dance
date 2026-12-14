"use client";

import { Building2, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { useLookups } from "@/components/task-form";
import { Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Progress, Select, Skeleton, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { BranchPerf } from "@/lib/types";

type Branch = { id: string; name: string; code: string; city: string | null; address: string | null; phone: string | null; email: string | null; status: string; manager: { id: string; name: string } | null; stats: BranchPerf };

export default function BranchesPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi<Branch[]>("/branches");
  const { data: lk } = useLookups();
  const [f, setF] = useState<null | { name: string; code: string; city: string; address: string; phone: string; email: string; manager_id: string }>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!f) return;
    setBusy(true);
    try {
      await api("/branches", { body: { ...f, city: f.city || null, address: f.address || null, phone: f.phone || null, email: f.email || null, manager_id: f.manager_id || null } });
      toast.success("Branch created");
      setF(null);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Branches"
        actions={
          can("owner") && (
            <Button onClick={() => setF({ name: "", code: "", city: "", address: "", phone: "", email: "", manager_id: "" })}>
              <Plus className="h-4 w-4" /> New branch
            </Button>
          )
        }
      />
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? (
        <Skeleton className="h-64" />
      ) : !data?.length ? (
        <Card>
          <Empty title="No branches" />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data.map((b) => (
            <Link key={b.id} href={`/branches/${b.id}`}>
              <Card className="h-full p-4 transition-colors hover:border-primary/50">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-2">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary/15">
                      <Building2 className="h-4 w-4 text-primary" />
                    </div>
                    <div>
                      <p className="font-medium">{b.name}</p>
                      <p className="text-xs text-muted">
                        {b.code} · {b.city || "-"} · {b.manager?.name || "No manager"}
                      </p>
                    </div>
                  </div>
                  <StatusBadge status={b.status === "active" ? b.stats.status : b.status} />
                </div>
                <div className="mt-4 grid grid-cols-4 gap-2 text-center">
                  {[
                    ["Staff", b.stats.employees],
                    ["Students", b.stats.active_students],
                    ["Projects", b.stats.active_projects],
                    ["Overdue", b.stats.overdue_tasks],
                  ].map(([k, v]) => (
                    <div key={k as string}>
                      <p className={`text-lg font-semibold tabular-nums ${k === "Overdue" && Number(v) > 0 ? "text-primary" : ""}`}>{v}</p>
                      <p className="text-[11px] text-muted">{k}</p>
                    </div>
                  ))}
                </div>
                <div className="mt-3 space-y-1.5 text-xs">
                  <div className="flex items-center gap-2">
                    <span className="w-24 text-muted">Task completion</span>
                    <Progress value={b.stats.completion_rate} />
                    <span className="w-10 text-right tabular-nums">{b.stats.completion_rate}%</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="w-24 text-muted">Attendance 30d</span>
                    <Progress value={b.stats.attendance_pct} tone="success" />
                    <span className="w-10 text-right tabular-nums">{b.stats.attendance_pct}%</span>
                  </div>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      {f && (
        <Modal open onClose={() => setF(null)} title="New branch" footer={<Button onClick={save} loading={busy} disabled={f.name.length < 2 || f.code.length < 2}>Create</Button>}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Name">
              <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
            </Field>
            <Field label="Code">
              <Input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase() })} maxLength={20} />
            </Field>
            <Field label="City">
              <Input value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} />
            </Field>
            <Field label="Phone">
              <Input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} />
            </Field>
            <Field label="Address" className="sm:col-span-2">
              <Input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} />
            </Field>
            <Field label="Email">
              <Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
            </Field>
            <Field label="Manager">
              <Select value={f.manager_id} onChange={(e) => setF({ ...f, manager_id: e.target.value })}>
                <option value="">Assign later</option>
                {lk?.people
                  .filter((p) => p.role === "branch_manager")
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </Select>
            </Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
