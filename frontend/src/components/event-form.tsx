"use client";

import { AlertTriangle } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { useLookups } from "@/components/task-form";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import type { EventItem } from "@/lib/types";
import { fmtDateTime, isoToLocalInput, label, localInputToIso } from "@/lib/utils";

export const EVENT_CATS = ["wedding", "wedding_rehearsal", "dance_shoot", "movie_choreography", "dance_class", "studio_booking", "corporate_event", "live_performance", "custom"];
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

type Conflicts = {
  employee: { employee: string | null; event_title: string; start_at: string; end_at: string }[];
  studio: { title: string; type: string; start_at: string; end_at: string }[];
};

export function EventFormModal({ open, onClose, onDone, initial, defaultStart }: { open: boolean; onClose: () => void; onDone?: (id?: string) => void; initial?: EventItem; defaultStart?: string }) {
  const { data: lk } = useLookups();
  const editing = !!initial;
  const [f, setF] = useState(() => ({
    title: initial?.title || "",
    category: initial?.category || "wedding_rehearsal",
    branch_id: initial?.branch?.id || "",
    department_id: initial?.department?.id || "",
    studio_id: initial?.studio?.id || "",
    project_id: initial?.project_id || "",
    client_name: initial?.client_name || "",
    venue: initial?.venue || "",
    description: initial?.description || "",
    start: initial ? isoToLocalInput(initial.start_at) : defaultStart || "",
    end: initial ? isoToLocalInput(initial.end_at) : "",
    priority: initial?.priority || "medium",
    status: initial?.status || "scheduled",
    budget: initial?.budget ? String(initial.budget) : "",
    assignees: initial?.assignees.map((a) => a.id) || ([] as string[]),
    repeat: false,
    by_weekday: [] as number[],
    count: "8",
    apply_to_series: false,
  }));
  const [conf, setConf] = useState<Conflicts | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string, v: unknown) => setF((x) => ({ ...x, [k]: v }));

  useEffect(() => {
    if (!f.start || f.end) return;
    const d = new Date(f.start + ":00Z");
    d.setUTCHours(d.getUTCHours() + 2);
    set("end", d.toISOString().slice(0, 16));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.start]);

  const recurrence = f.repeat && !editing ? { freq: "weekly", by_weekday: f.by_weekday, count: Number(f.count) || 1 } : null;

  // Live conflict preview (never saves anything).
  useEffect(() => {
    if (!f.start || !f.end || f.end <= f.start) {
      setConf(null);
      return;
    }
    const t = setTimeout(async () => {
      try {
        const r = await api<Conflicts>("/events/check-conflicts", {
          body: {
            start_at: localInputToIso(f.start),
            end_at: localInputToIso(f.end),
            assignee_ids: f.assignees,
            studio_id: f.studio_id || null,
            exclude_event_id: initial?.id || null,
            recurrence,
          },
        });
        setConf(r);
      } catch {
        setConf(null);
      }
    }, 400);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [f.start, f.end, f.studio_id, f.assignees.join(","), f.repeat, f.by_weekday.join(","), f.count]);

  const save = async (allowEmployee = false) => {
    if (f.title.length < 2) return toast.error("Title is required");
    if (!f.branch_id) return toast.error("Choose a branch");
    if (!f.start || !f.end || f.end <= f.start) return toast.error("End time must be after start time");
    if (recurrence && !recurrence.by_weekday.length) return toast.error("Pick at least one weekday for the recurrence");
    setBusy(true);
    const common = {
      title: f.title,
      category: f.category,
      department_id: f.department_id || null,
      studio_id: f.studio_id || null,
      client_name: f.client_name || null,
      venue: f.venue || null,
      description: f.description || null,
      start_at: localInputToIso(f.start),
      end_at: localInputToIso(f.end),
      priority: f.priority,
      status: f.status,
      budget: f.budget ? Number(f.budget) : null,
      assignee_ids: f.assignees,
      allow_employee_conflicts: allowEmployee,
    };
    try {
      if (editing) {
        await api(`/events/${initial!.id}`, { method: "PATCH", body: { ...common, apply_to_series: f.apply_to_series } });
        toast.success("Event updated - assigned people notified");
        onDone?.(initial!.id);
      } else {
        const r = await api<{ id: string; occurrences_created: number }>("/events", {
          body: { ...common, branch_id: f.branch_id, project_id: f.project_id || null, recurrence },
        });
        toast.success(r.occurrences_created > 1 ? `${r.occurrences_created} occurrences scheduled` : "Event scheduled");
        onDone?.(r.id);
      }
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.detail && typeof e.detail === "object") {
        const d = e.detail as { studio_conflicts: Conflicts["studio"]; employee_conflicts: Conflicts["employee"]; can_override_employee_conflicts: boolean };
        setConf({ studio: d.studio_conflicts, employee: d.employee_conflicts });
        toast.error(d.can_override_employee_conflicts ? "Employee schedule clash - review below and override if intended." : "The studio is already booked for that time. Nothing was saved.");
      } else toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const people = (lk?.people || []).filter((p) => !f.branch_id || p.branch_id === f.branch_id);
  const hasStudio = !!conf?.studio.length;
  const hasEmp = !!conf?.employee.length;

  return (
    <Modal open={open} onClose={onClose} title={editing ? `Edit ${initial!.code}` : "Schedule event"} wide>
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Title" className="md:col-span-2">
          <Input value={f.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. Sangeet rehearsal" />
        </Field>
        <Field label="Category">
          <Select value={f.category} onChange={(e) => set("category", e.target.value)}>
            {EVENT_CATS.map((c) => (
              <option key={c} value={c}>
                {label(c)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Branch">
          <Select value={f.branch_id} disabled={editing} onChange={(e) => setF((x) => ({ ...x, branch_id: e.target.value, studio_id: "", department_id: "", assignees: [] }))}>
            <option value="">Select…</option>
            {lk?.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Department">
          <Select value={f.department_id} onChange={(e) => set("department_id", e.target.value)}>
            <option value="">None</option>
            {lk?.departments
              .filter((d) => d.branch_id === f.branch_id)
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
          </Select>
        </Field>
        <Field label="Studio" hint="Studio double-booking is always blocked">
          <Select value={f.studio_id} onChange={(e) => set("studio_id", e.target.value)}>
            <option value="">No studio / external venue</option>
            {lk?.studios
              .filter((s) => s.branch_id === f.branch_id)
              .map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
          </Select>
        </Field>
        <Field label="Start (IST)">
          <Input type="datetime-local" value={f.start} onChange={(e) => set("start", e.target.value)} />
        </Field>
        <Field label="End (IST)">
          <Input type="datetime-local" value={f.end} onChange={(e) => set("end", e.target.value)} />
        </Field>
        {!editing && (
          <Field label="Project">
            <Select value={f.project_id} onChange={(e) => set("project_id", e.target.value)}>
              <option value="">None</option>
              {lk?.projects
                .filter((p) => p.branch_id === f.branch_id)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
            </Select>
          </Field>
        )}
        <Field label="Venue">
          <Input value={f.venue} onChange={(e) => set("venue", e.target.value)} placeholder="Studio or address" />
        </Field>
        <Field label="Client">
          <Input value={f.client_name} onChange={(e) => set("client_name", e.target.value)} />
        </Field>
        <Field label="Priority">
          <Select value={f.priority} onChange={(e) => set("priority", e.target.value)}>
            {["low", "medium", "high", "critical"].map((p) => (
              <option key={p}>{p}</option>
            ))}
          </Select>
        </Field>
        <Field label="Status">
          <Select value={f.status} onChange={(e) => set("status", e.target.value)}>
            {["scheduled", "confirmed", "in_progress", "completed", "cancelled"].map((s) => (
              <option key={s} value={s}>
                {label(s)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Budget (INR)">
          <Input type="number" min={0} value={f.budget} onChange={(e) => set("budget", e.target.value)} />
        </Field>
        <Field label={`Assigned people (${f.assignees.length})`} className="md:col-span-2">
          <div className="flex max-h-32 flex-wrap gap-1.5 overflow-y-auto rounded-lg border border-border bg-surface-2 p-2">
            {people.length === 0 && <span className="text-xs text-muted">Choose a branch first</span>}
            {people.map((p) => {
              const on = f.assignees.includes(p.id);
              return (
                <button
                  type="button"
                  key={p.id}
                  onClick={() => set("assignees", on ? f.assignees.filter((x) => x !== p.id) : [...f.assignees, p.id])}
                  className={`cursor-pointer rounded-md border px-2 py-0.5 text-xs ${on ? "border-primary bg-primary/20 text-primary" : "border-border text-muted hover:text-fg"}`}
                >
                  {p.name}
                </button>
              );
            })}
          </div>
        </Field>
        <Field label="Description" className="md:col-span-2">
          <Textarea rows={2} value={f.description} onChange={(e) => set("description", e.target.value)} />
        </Field>
        {!editing ? (
          <div className="space-y-2 md:col-span-2">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="accent-primary" checked={f.repeat} onChange={(e) => set("repeat", e.target.checked)} /> Repeat weekly (e.g. recurring dance classes)
            </label>
            {f.repeat && (
              <div className="flex flex-wrap items-center gap-2">
                {DAYS.map((d, i) => (
                  <button
                    type="button"
                    key={d}
                    onClick={() => set("by_weekday", f.by_weekday.includes(i) ? f.by_weekday.filter((x) => x !== i) : [...f.by_weekday, i])}
                    className={`cursor-pointer rounded-md border px-2 py-1 text-xs ${f.by_weekday.includes(i) ? "border-primary bg-primary/20" : "border-border text-muted"}`}
                  >
                    {d}
                  </button>
                ))}
                <span className="ml-2 text-xs text-muted">Occurrences</span>
                <Input type="number" min={1} max={104} className="w-20" value={f.count} onChange={(e) => set("count", e.target.value)} />
              </div>
            )}
          </div>
        ) : (
          initial?.parent_event_id || (initial?.recurrence as object | null) ? (
            <label className="flex items-center gap-2 text-sm md:col-span-2">
              <input type="checkbox" className="accent-primary" checked={f.apply_to_series} onChange={(e) => set("apply_to_series", e.target.checked)} /> Apply changes to all future occurrences in the series
            </label>
          ) : null
        )}

        {(hasStudio || hasEmp) && (
          <div className="space-y-2 rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm md:col-span-2">
            <p className="flex items-center gap-2 font-medium text-primary">
              <AlertTriangle className="h-4 w-4" /> Scheduling conflicts
            </p>
            {conf!.studio.map((c, i) => (
              <p key={"s" + i} className="text-xs">
                Studio booked: <b>{c.title}</b> ({fmtDateTime(c.start_at)} - {fmtDateTime(c.end_at)})
              </p>
            ))}
            {conf!.employee.map((c, i) => (
              <p key={"e" + i} className="text-xs">
                {c.employee} is already on <b>{c.event_title}</b> ({fmtDateTime(c.start_at)} - {fmtDateTime(c.end_at)})
              </p>
            ))}
            {hasStudio ? (
              <p className="text-xs text-muted">Choose another studio or time. Studio bookings are never overwritten.</p>
            ) : (
              <Button size="sm" variant="danger" onClick={() => save(true)} loading={busy}>
                Schedule anyway (override employee clash - audited)
              </Button>
            )}
          </div>
        )}
        {conf && !hasStudio && !hasEmp && f.start && <p className="text-xs text-fg md:col-span-2">No conflicts for the selected time, studio and people.</p>}

        <div className="flex justify-end gap-2 md:col-span-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => save(false)} loading={busy} disabled={hasStudio}>
            {editing ? "Save changes" : "Schedule"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
