"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { useLookups } from "@/components/task-form";
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Modal, PageHeader, Progress, Select, Skeleton, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Batch } from "@/lib/types";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const blank = { branch_id: "", name: "", dance_style: "", level: "", instructor_id: "", studio_id: "", class_days: [] as number[], start_time: "18:00", end_time: "19:30", capacity: "25", grace_minutes: "" };

export default function BatchesPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi<Batch[]>("/batches");
  const { data: lk } = useLookups();
  const [form, setForm] = useState<(typeof blank & { id?: string }) | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    if (!form) return;
    if (!form.class_days.length) return toast.error("Pick at least one class day");
    setBusy(true);
    const body = {
      name: form.name,
      dance_style: form.dance_style,
      level: form.level || null,
      instructor_id: form.instructor_id || null,
      studio_id: form.studio_id || null,
      class_days: form.class_days,
      start_time: form.start_time,
      end_time: form.end_time,
      capacity: Number(form.capacity),
      grace_minutes: form.grace_minutes ? Number(form.grace_minutes) : null,
    };
    try {
      if (form.id) await api(`/batches/${form.id}`, { method: "PATCH", body });
      else await api("/batches", { body: { ...body, branch_id: form.branch_id } });
      toast.success("Batch saved");
      setForm(null);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const toggleActive = async (b: Batch) => {
    try {
      await api(`/batches/${b.id}`, { method: "PATCH", body: { is_active: !b.is_active } });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const f = form;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Batches"
        description="Recurring classes. The attendance window opens 30 minutes before start and closes after the grace period."
        actions={
          can("owner", "branch_manager", "receptionist") && (
            <Button onClick={() => setForm({ ...blank })}>
              <Plus className="h-4 w-4" /> New batch
            </Button>
          )
        }
      />
      <ErrorBox error={error} onRetry={reload} />
      <Card>
        {loading && !data ? (
          <Skeleton className="m-4 h-64" />
        ) : !data?.length ? (
          <Empty title="No batches yet" />
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Batch</Th>
                <Th>Branch</Th>
                <Th>Days</Th>
                <Th>Time</Th>
                <Th>Instructor</Th>
                <Th>Studio</Th>
                <Th>Enrolment</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {data.map((b) => (
                <tr key={b.id} className={b.is_active ? "" : "opacity-50"}>
                  <Td>
                    <p className="font-medium">{b.name}</p>
                    <p className="text-xs text-muted">
                      {b.dance_style} {b.level ? `· ${b.level}` : ""}
                    </p>
                  </Td>
                  <Td>{b.branch?.name}</Td>
                  <Td className="text-xs">{b.class_days.map((d) => DAYS[d]).join(", ")}</Td>
                  <Td className="whitespace-nowrap text-xs">
                    {b.start_time}-{b.end_time}
                  </Td>
                  <Td>{b.instructor?.name || "-"}</Td>
                  <Td>{b.studio?.name || "-"}</Td>
                  <Td className="w-32">
                    <Progress value={((b.enrolled ?? 0) / b.capacity) * 100} tone={(b.enrolled ?? 0) >= b.capacity ? "danger" : undefined} />
                    <span className="text-xs text-muted">
                      {b.enrolled ?? 0}/{b.capacity}
                    </span>
                  </Td>
                  <Td className="whitespace-nowrap text-right">
                    <Link href={`/attendance?batch=${b.id}`} className="mr-2 text-xs text-primary hover:underline">
                      Roster
                    </Link>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        setForm({
                          id: b.id,
                          branch_id: b.branch?.id || "",
                          name: b.name,
                          dance_style: b.dance_style || "",
                          level: b.level || "",
                          instructor_id: b.instructor?.id || "",
                          studio_id: b.studio?.id || "",
                          class_days: b.class_days,
                          start_time: b.start_time,
                          end_time: b.end_time,
                          capacity: String(b.capacity),
                          grace_minutes: b.grace_minutes ? String(b.grace_minutes) : "",
                        })
                      }
                    >
                      Edit
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => toggleActive(b)}>
                      {b.is_active ? "Deactivate" : "Activate"}
                    </Button>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>
      {f && (
        <Modal
          open
          wide
          onClose={() => setForm(null)}
          title={f.id ? "Edit batch" : "New batch"}
          footer={
            <Button onClick={save} loading={busy} disabled={f.name.length < 2 || f.dance_style.length < 2 || (!f.id && !f.branch_id)}>
              Save
            </Button>
          }
        >
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Branch">
              <Select value={f.branch_id} disabled={!!f.id} onChange={(e) => setForm({ ...f, branch_id: e.target.value, studio_id: "", instructor_id: "" })}>
                <option value="">Select…</option>
                {lk?.branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Name">
              <Input value={f.name} onChange={(e) => setForm({ ...f, name: e.target.value })} placeholder="Evening Contemporary" />
            </Field>
            <Field label="Dance style">
              <Input value={f.dance_style} onChange={(e) => setForm({ ...f, dance_style: e.target.value })} />
            </Field>
            <Field label="Level">
              <Input value={f.level} onChange={(e) => setForm({ ...f, level: e.target.value })} placeholder="Beginner / Intermediate…" />
            </Field>
            <Field label="Instructor">
              <Select value={f.instructor_id} onChange={(e) => setForm({ ...f, instructor_id: e.target.value })}>
                <option value="">None</option>
                {lk?.people
                  .filter((p) => p.branch_id === f.branch_id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label="Studio">
              <Select value={f.studio_id} onChange={(e) => setForm({ ...f, studio_id: e.target.value })}>
                <option value="">None</option>
                {lk?.studios
                  .filter((s) => s.branch_id === f.branch_id)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            </Field>
            <Field label="Class days" className="md:col-span-2">
              <div className="flex gap-1">
                {DAYS.map((d, i) => (
                  <button
                    type="button"
                    key={d}
                    onClick={() => setForm({ ...f, class_days: f.class_days.includes(i) ? f.class_days.filter((x) => x !== i) : [...f.class_days, i].sort() })}
                    className={`cursor-pointer rounded-md border px-2.5 py-1 text-xs ${f.class_days.includes(i) ? "border-primary bg-primary/20" : "border-border text-muted"}`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="Start time">
              <Input type="time" value={f.start_time} onChange={(e) => setForm({ ...f, start_time: e.target.value })} />
            </Field>
            <Field label="End time">
              <Input type="time" value={f.end_time} onChange={(e) => setForm({ ...f, end_time: e.target.value })} />
            </Field>
            <Field label="Capacity">
              <Input type="number" min={1} value={f.capacity} onChange={(e) => setForm({ ...f, capacity: e.target.value })} />
            </Field>
            <Field label="Grace minutes" hint="Blank = organisation default">
              <Input type="number" min={0} max={240} value={f.grace_minutes} onChange={(e) => setForm({ ...f, grace_minutes: e.target.value })} />
            </Field>
          </div>
          <p className="mt-3 text-xs text-muted">
            <Badge tone="info">Tip</Badge> Studio clashes between batches and events are checked when bookings are made.
          </p>
        </Modal>
      )}
    </div>
  );
}
