"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { useLookups } from "@/components/task-form";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Pager, Select, Skeleton, StatusBadge, Table, Td, Th, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Batch, Page, Student } from "@/lib/types";
import { fmtDate, inr } from "@/lib/utils";

const phone = z.string().regex(/^\+?[0-9 ()-]{7,20}$/, "Enter a valid phone number").or(z.literal(""));
const schema = z
  .object({
    full_name: z.string().min(2, "Name is required").max(160),
    phone: phone.optional(),
    email: z.string().email("Invalid email").or(z.literal("")).optional(),
    date_of_birth: z.string().optional(),
    parent_name: z.string().optional(),
    parent_phone: phone.optional(),
    branch_id: z.string().uuid("Choose a branch"),
    batch_ids: z.array(z.string()),
    membership_plan: z.string().optional(),
    membership_months: z.string().optional(),
    fee_amount: z.string().optional(),
    payment_status: z.enum(["paid", "pending"]).optional(),
    payment_method: z.enum(["cash", "upi", "card", "bank"]).optional(),
    notes: z.string().optional(),
  })
  .refine((v) => v.phone || v.parent_phone, { message: "Provide a phone or parent phone", path: ["phone"] })
  .refine(
    (v) => {
      if (!v.date_of_birth) return true;
      const age = (Date.now() - new Date(v.date_of_birth).getTime()) / (365.25 * 86400000);
      return age >= 18 || !!v.parent_phone;
    },
    { message: "Parent phone is required for students under 18", path: ["parent_phone"] },
  );
type F = z.infer<typeof schema>;

function Register({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const { data: lk } = useLookups();
  const batches = useApi<Batch[]>("/batches");
  const { register, handleSubmit, watch, formState } = useForm<F>({
    resolver: zodResolver(schema),
    defaultValues: { batch_ids: [], payment_status: "paid", payment_method: "upi", membership_months: "1" },
  });
  const bid = watch("branch_id");
  const plan = watch("membership_plan");
  const onSubmit = async (v: F) => {
    try {
      const s = await api<{ id: string }>("/students", {
        body: {
          full_name: v.full_name,
          phone: v.phone || null,
          email: v.email || null,
          date_of_birth: v.date_of_birth || null,
          parent_name: v.parent_name || null,
          parent_phone: v.parent_phone || null,
          branch_id: v.branch_id,
          batch_ids: v.batch_ids,
          membership_plan: v.membership_plan || null,
          membership_months: v.membership_plan ? Number(v.membership_months || 1) : null,
          fee_amount: v.membership_plan && v.fee_amount ? Number(v.fee_amount) : null,
          payment_status: v.membership_plan && v.fee_amount ? v.payment_status : null,
          payment_method: v.membership_plan && v.fee_amount && v.payment_status === "paid" ? v.payment_method : null,
          notes: v.notes || null,
        },
      });
      toast.success("Student registered - QR card generated");
      router.push(`/students/${s.id}`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const e = formState.errors;
  return (
    <Modal open={open} onClose={onClose} title="Register student" wide>
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4 md:grid-cols-2">
        <Field label="Full name" error={e.full_name?.message}>
          <Input {...register("full_name")} />
        </Field>
        <Field label="Branch" error={e.branch_id?.message}>
          <Select {...register("branch_id")}>
            <option value="">Select…</option>
            {lk?.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Phone" error={e.phone?.message}>
          <Input {...register("phone")} placeholder="+91…" />
        </Field>
        <Field label="Email" error={e.email?.message}>
          <Input type="email" {...register("email")} />
        </Field>
        <Field label="Date of birth">
          <Input type="date" {...register("date_of_birth")} />
        </Field>
        <div />
        <Field label="Parent / guardian name">
          <Input {...register("parent_name")} />
        </Field>
        <Field label="Parent phone" error={e.parent_phone?.message} hint="Required for minors">
          <Input {...register("parent_phone")} />
        </Field>
        <Field label="Batches" className="md:col-span-2">
          <div className="flex flex-wrap gap-2 rounded-lg border border-border bg-surface-2 p-2">
            {!bid && <span className="text-xs text-muted">Choose a branch first</span>}
            {batches.data
              ?.filter((b) => b.branch?.id === bid && b.is_active)
              .map((b) => (
                <label key={b.id} className="flex items-center gap-1.5 text-xs">
                  <input type="checkbox" value={b.id} {...register("batch_ids")} className="accent-primary" />
                  {b.name} ({b.start_time}, {b.enrolled ?? 0}/{b.capacity})
                </label>
              ))}
          </div>
        </Field>
        <Field label="Membership plan">
          <Input {...register("membership_plan")} placeholder="e.g. 3-month Contemporary" />
        </Field>
        <Field label="Months">
          <Input type="number" min={1} max={24} {...register("membership_months")} disabled={!plan} />
        </Field>
        <Field label="Fee (INR)">
          <Input type="number" min={0} {...register("fee_amount")} disabled={!plan} />
        </Field>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Payment">
            <Select {...register("payment_status")} disabled={!plan}>
              <option value="paid">Paid</option>
              <option value="pending">Pending</option>
            </Select>
          </Field>
          <Field label="Method">
            <Select {...register("payment_method")} disabled={!plan}>
              {["cash", "upi", "card", "bank"].map((m) => (
                <option key={m} value={m}>
                  {m.toUpperCase()}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="Notes" className="md:col-span-2">
          <Textarea rows={2} {...register("notes")} />
        </Field>
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={formState.isSubmitting}>
            Register
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function Inner() {
  const sp = useSearchParams();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("active");
  const [fee, setFee] = useState("");
  const [batch, setBatch] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(sp.get("new") === "1");
  const batches = useApi<Batch[]>("/batches");
  const { data, error, loading, reload } = useApi<Page<Student>>("/students", { q, status, fee_status: fee, batch_id: batch, page, page_size: 25 });

  return (
    <div className="space-y-4">
      <PageHeader
        title="Students"
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" /> Register student
          </Button>
        }
      />
      <div className="flex flex-wrap gap-2">
        <div className="relative">
          <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
          <Input className="w-60 pl-8" placeholder="Name, phone or email…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        </div>
        <Select className="w-36" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </Select>
        <Select className="w-40" value={fee} onChange={(e) => { setFee(e.target.value); setPage(1); }}>
          <option value="">Any fee status</option>
          <option value="pending">Fees pending</option>
        </Select>
        <Select className="w-56" value={batch} onChange={(e) => { setBatch(e.target.value); setPage(1); }}>
          <option value="">All batches</option>
          {batches.data?.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name} - {b.branch?.name}
            </option>
          ))}
        </Select>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      <Card>
        {loading && !data ? (
          <Skeleton className="m-4 h-64" />
        ) : data?.items.length === 0 ? (
          <Empty title="No students found" />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Phone</Th>
                  <Th>Branch</Th>
                  <Th>Batches</Th>
                  <Th>Membership</Th>
                  <Th className="text-right">Fee due</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {data?.items.map((s) => (
                  <tr key={s.id} className="hover:bg-surface-2/50">
                    <Td>
                      <Link href={`/students/${s.id}`} className="font-medium hover:text-primary">
                        {s.full_name}
                      </Link>
                    </Td>
                    <Td className="text-muted">{s.phone || s.parent_phone || "-"}</Td>
                    <Td>{s.branch?.name}</Td>
                    <Td className="text-xs text-muted">{s.batches.map((b) => b.name).join(", ") || "-"}</Td>
                    <Td className="text-xs">
                      {s.membership ? (
                        <>
                          {s.membership.plan_name}
                          <span className={s.membership.days_left <= 14 ? "ml-1 text-fg" : "ml-1 text-muted"}>(until {fmtDate(s.membership.end_date)})</span>
                        </>
                      ) : (
                        <Badge tone="warning">None</Badge>
                      )}
                    </Td>
                    <Td className={`text-right tabular-nums ${s.fee_due ? "text-fg" : "text-muted"}`}>{s.fee_due ? inr(s.fee_due) : "-"}</Td>
                    <Td>
                      <StatusBadge status={s.status} />
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            {data && <Pager page={page} pageSize={25} total={data.total} onPage={setPage} />}
          </>
        )}
      </Card>
      {creating && <Register open onClose={() => setCreating(false)} />}
    </div>
  );
}

export default function StudentsPage() {
  return (
    <Suspense>
      <Inner />
    </Suspense>
  );
}
