"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { useLookups } from "@/components/task-form";
import { Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Skeleton, Table, Td, Th, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { label } from "@/lib/utils";

const CATS = ["wedding_choreography", "dance_shoots", "movie_entertainment", "dance_classes", "studio_management", "corporate_events", "live_performances", "custom_projects"];
type Dept = { id: string; branch_id: string; name: string; category: string; description: string | null; head: { id: string; name: string } | null; branch_name: string; employees: number; active_projects: number };

export default function DepartmentsPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi<Dept[]>("/departments");
  const { data: lk } = useLookups();
  const [f, setF] = useState<null | { id?: string; branch_id: string; name: string; category: string; description: string; head_id: string }>(null);
  const owner = can("owner");

  const save = async () => {
    if (!f) return;
    try {
      if (f.id) await api(`/departments/${f.id}`, { method: "PATCH", body: { name: f.name, description: f.description || null, head_id: f.head_id || null } });
      else await api("/departments", { body: { branch_id: f.branch_id, name: f.name, category: f.category, description: f.description || null, head_id: f.head_id || null } });
      toast.success("Department saved");
      setF(null);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const grouped = (data || []).reduce<Record<string, Dept[]>>((a, d) => ({ ...a, [d.branch_name]: [...(a[d.branch_name] || []), d] }), {});
  return (
    <div className="space-y-4">
      <PageHeader
        title="Departments"
        actions={
          owner && (
            <Button onClick={() => setF({ branch_id: "", name: "", category: "wedding_choreography", description: "", head_id: "" })}>
              <Plus className="h-4 w-4" /> New department
            </Button>
          )
        }
      />
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? (
        <Skeleton className="h-64" />
      ) : !data?.length ? (
        <Card>
          <Empty title="No departments" />
        </Card>
      ) : (
        Object.entries(grouped).map(([branch, depts]) => (
          <Card key={branch}>
            <div className="border-b border-border px-4 py-2 text-sm font-semibold">{branch}</div>
            <Table>
              <thead>
                <tr>
                  <Th>Department</Th>
                  <Th>Category</Th>
                  <Th>Head</Th>
                  <Th className="text-right">Staff</Th>
                  <Th className="text-right">Active projects</Th>
                  <Th />
                </tr>
              </thead>
              <tbody>
                {depts.map((d) => (
                  <tr key={d.id}>
                    <Td className="font-medium">{d.name}</Td>
                    <Td className="text-muted">{label(d.category)}</Td>
                    <Td>{d.head?.name || <span className="text-muted">Unassigned</span>}</Td>
                    <Td className="text-right tabular-nums">{d.employees}</Td>
                    <Td className="text-right tabular-nums">{d.active_projects}</Td>
                    <Td className="text-right">
                      {owner && (
                        <Button size="sm" variant="ghost" onClick={() => setF({ id: d.id, branch_id: d.branch_id, name: d.name, category: d.category, description: d.description || "", head_id: d.head?.id || "" })}>
                          Edit
                        </Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        ))
      )}
      {f && (
        <Modal open onClose={() => setF(null)} title={f.id ? "Edit department" : "New department"} footer={<Button onClick={save} disabled={f.name.length < 2 || !f.branch_id}>Save</Button>}>
          <div className="grid gap-3">
            <Field label="Branch">
              <Select value={f.branch_id} disabled={!!f.id} onChange={(e) => setF({ ...f, branch_id: e.target.value, head_id: "" })}>
                <option value="">Select…</option>
                {lk?.branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Name">
              <Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
            </Field>
            <Field label="Category">
              <Select value={f.category} disabled={!!f.id} onChange={(e) => setF({ ...f, category: e.target.value })}>
                {CATS.map((c) => (
                  <option key={c} value={c}>
                    {label(c)}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Department head">
              <Select value={f.head_id} onChange={(e) => setF({ ...f, head_id: e.target.value })}>
                <option value="">None</option>
                {lk?.people
                  .filter((p) => p.branch_id === f.branch_id && ["department_head", "branch_manager"].includes(p.role))
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({label(p.role)})
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label="Description">
              <Textarea rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />
            </Field>
          </div>
        </Modal>
      )}
    </div>
  );
}
