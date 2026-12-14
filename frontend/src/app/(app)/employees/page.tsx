"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Search } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { useLookups } from "@/components/task-form";
import { Avatar, Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Pager, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page, Profile, Role } from "@/lib/types";
import { fmtDateTime, ROLE_LABEL } from "@/lib/utils";

const schema = z.object({
  full_name: z.string().min(2, "Name is required"),
  email: z.string().email("Invalid email"),
  phone: z.string().optional(),
  role: z.enum(["owner", "branch_manager", "department_head", "employee", "receptionist"]),
  job_title: z.string().optional(),
  primary_branch_id: z.string().uuid("Choose a branch"),
  department_id: z.string().optional(),
  whatsapp_opt_in: z.boolean(),
  password: z.string().min(10, "At least 10 characters").or(z.literal("")).optional(),
});
type F = z.infer<typeof schema>;

function NewEmployee({ onClose, onDone, authMode }: { onClose: () => void; onDone: () => void; authMode: string }) {
  const { me } = useAuth();
  const { data: lk } = useLookups();
  const { register, handleSubmit, watch, formState } = useForm<F>({ resolver: zodResolver(schema), defaultValues: { role: "employee", whatsapp_opt_in: false } });
  const bid = watch("primary_branch_id");
  const roles: Role[] = me?.role === "owner" ? ["branch_manager", "department_head", "employee", "receptionist", "owner"] : ["department_head", "employee", "receptionist"];
  const onSubmit = async (v: F) => {
    try {
      await api("/employees", {
        body: { ...v, phone: v.phone || null, job_title: v.job_title || null, department_id: v.department_id || null, password: v.password || null },
      });
      toast.success(authMode === "supabase" ? "Employee created - Supabase sent an invite email" : "Employee account created");
      onDone();
      onClose();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const e = formState.errors;
  return (
    <Modal open onClose={onClose} title="Add employee" wide>
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-3 md:grid-cols-2">
        <Field label="Full name" error={e.full_name?.message}>
          <Input {...register("full_name")} />
        </Field>
        <Field label="Email" error={e.email?.message}>
          <Input type="email" {...register("email")} />
        </Field>
        <Field label="Phone (for WhatsApp)">
          <Input {...register("phone")} placeholder="+91…" />
        </Field>
        <Field label="Job title">
          <Input {...register("job_title")} placeholder="Choreographer" />
        </Field>
        <Field label="Role">
          <Select {...register("role")}>
            {roles.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABEL[r]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Branch" error={e.primary_branch_id?.message}>
          <Select {...register("primary_branch_id")}>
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
        {authMode === "local" && (
          <Field label="Initial password" error={e.password?.message} hint="Share securely; the user should change it after first login">
            <Input type="password" autoComplete="new-password" {...register("password")} />
          </Field>
        )}
        <label className="flex items-center gap-2 text-sm md:col-span-2">
          <input type="checkbox" className="accent-primary" {...register("whatsapp_opt_in")} /> Employee consents to WhatsApp notifications
        </label>
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={formState.isSubmitting}>
            Create
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function EmployeesPage() {
  const { can, me } = useAuth();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const { data, error, loading, reload } = useApi<Page<Profile>>("/employees", { q, role, page, page_size: 25 });

  const toggle = async (p: Profile) => {
    if (!confirm(`${p.is_active ? "Deactivate" : "Reactivate"} ${p.full_name}?${p.is_active ? " They will no longer be able to sign in." : ""}`)) return;
    try {
      await api(`/employees/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Employees"
        actions={
          can("owner", "branch_manager") && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="h-4 w-4" /> Add employee
            </Button>
          )
        }
      />
      <div className="flex flex-wrap gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
          <Input className="w-60 pl-8" placeholder="Name or email…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <Select className="w-48" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}>
          <option value="">All roles</option>
          {Object.entries(ROLE_LABEL).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Select>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      <Card>
        {loading && !data ? (
          <Skeleton className="m-4 h-64" />
        ) : data?.items.length === 0 ? (
          <Empty title="No employees found" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Role</Th>
                  <Th>Branch</Th>
                  <Th>Department</Th>
                  <Th>Phone</Th>
                  <Th>WhatsApp</Th>
                  <Th>Last login</Th>
                  <Th />
                </tr>
              </thead>
              <tbody>
                {data?.items.map((p) => (
                  <tr key={p.id} className={p.is_active ? "" : "opacity-50"}>
                    <Td>
                      <div className="flex items-center gap-2">
                        <Avatar name={p.full_name} />
                        <div>
                          <p className="font-medium">{p.full_name}</p>
                          <p className="text-xs text-muted">
                            {p.email} {p.job_title ? `· ${p.job_title}` : ""}
                          </p>
                        </div>
                      </div>
                    </Td>
                    <Td>{ROLE_LABEL[p.role]}</Td>
                    <Td>{p.branch_name || "-"}</Td>
                    <Td className="text-muted">{p.department_name || "-"}</Td>
                    <Td className="text-muted">{p.phone || "-"}</Td>
                    <Td>{p.whatsapp_opt_in ? <Badge tone="success">Opted in</Badge> : <Badge>Off</Badge>}</Td>
                    <Td className="text-xs text-muted">{fmtDateTime(p.last_login_at)}</Td>
                    <Td className="text-right">
                      {can("owner", "branch_manager") && p.id !== me?.user.id && p.role !== "owner" && (
                        <Button size="sm" variant="ghost" onClick={() => toggle(p)}>
                          {p.is_active ? "Deactivate" : "Reactivate"}
                        </Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            {data && <Pager page={page} pageSize={25} total={data.total} onPage={setPage} />}
          </>
        )}
      </Card>
      {creating && <NewEmployee onClose={() => setCreating(false)} onDone={reload} authMode={me?.integrations.auth || "local"} />}
    </div>
  );
}
