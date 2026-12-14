"use client";

import { DoorOpen, Plus, Wrench, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Field, Input, Modal, PageHeader, Select, Skeleton, StatusBadge } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import { fmtDate, fmtTime, inr, localInputToIso, todayIST } from "@/lib/utils";

type Booking = { id: string; studio: { id: string; name: string }; title: string; booking_type: string; start_at: string; end_at: string; status: string; event_id: string | null };
type Studio = {
  id: string;
  branch: { id: string; name: string };
  name: string;
  capacity: number;
  area_sqft: number | null;
  hourly_rate: number | null;
  status: string;
  equipment: { name: string; qty: number; condition: string }[];
  maintenance_log: { date: string; note: string; by: string }[];
  occupied_now: Booking | null;
};

function DayView({ studio, onClose }: { studio: Studio; onClose: () => void }) {
  const { can } = useAuth();
  const [day, setDay] = useState(todayIST());
  const { data, reload } = useApi<{ bookings: Booking[] }>(`/studios/${studio.id}/availability`, { day });
  const [b, setB] = useState({ title: "", start: "", end: "", booking_type: "reservation" });
  const [note, setNote] = useState("");
  const admin = can("owner", "branch_manager", "receptionist");

  const book = async () => {
    try {
      await api(`/studios/${studio.id}/bookings`, { body: { title: b.title, start_at: localInputToIso(b.start), end_at: localInputToIso(b.end), booking_type: b.booking_type } });
      toast.success("Booked");
      setB({ title: "", start: "", end: "", booking_type: "reservation" });
      reload();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) toast.error("That slot overlaps an existing booking - nothing was changed.");
      else toast.error((e as Error).message);
    }
  };
  const cancel = async (id: string) => {
    if (!confirm("Cancel this booking?")) return;
    try {
      await api(`/studios/bookings/${id}/cancel`, { method: "POST" });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const addMaint = async () => {
    try {
      await api(`/studios/${studio.id}/maintenance`, { body: { note } });
      setNote("");
      toast.success("Maintenance logged");
      window.dispatchEvent(new Event("df:refresh"));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const hours = Array.from({ length: 17 }, (_, i) => i + 6);
  const toMin = (iso: string) => {
    const d = new Date(new Date(iso).getTime() + 330 * 60000);
    return d.getUTCHours() * 60 + d.getUTCMinutes();
  };

  return (
    <Modal open onClose={onClose} title={`${studio.name} - ${studio.branch.name}`} wide>
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <Input type="date" className="w-44" value={day} onChange={(e) => setDay(e.target.value)} />
          <span className="text-sm text-muted">{fmtDate(day)}</span>
        </div>
        <div className="relative h-[34rem] overflow-y-auto rounded-lg border border-border bg-surface-2">
          {hours.map((h) => (
            <div key={h} className="absolute left-0 right-0 border-t border-border/60 text-[10px] text-muted" style={{ top: (h - 6) * 32 }}>
              <span className="pl-1">{String(h).padStart(2, "0")}:00</span>
            </div>
          ))}
          {data?.bookings
            .filter((x) => x.status === "confirmed")
            .map((x) => {
              const s = Math.max(toMin(x.start_at), 360);
              const e = Math.min(toMin(x.end_at) || 1440, 1380);
              return (
                <div
                  key={x.id}
                  className={`absolute left-12 right-2 overflow-hidden rounded-md px-2 py-1 text-xs ${x.booking_type === "maintenance" ? "bg-warning/30" : "bg-primary/40"}`}
                  style={{ top: ((s - 360) / 60) * 32, height: Math.max(((e - s) / 60) * 32, 16) }}
                >
                  <div className="flex items-start justify-between gap-1">
                    <span className="font-medium">
                      {fmtTime(x.start_at)}-{fmtTime(x.end_at)} {x.title}
                    </span>
                    {admin && !x.event_id && (
                      <button onClick={() => cancel(x.id)} title="Cancel" className="text-muted hover:text-fg">
                        <X className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                  {x.event_id && (
                    <Link href={`/events/${x.event_id}`} className="text-[10px] underline">
                      event
                    </Link>
                  )}
                </div>
              );
            })}
        </div>
        {admin && (
          <div className="grid gap-2 rounded-lg border border-border p-3 md:grid-cols-5">
            <Field label="Booking title" className="md:col-span-2">
              <Input value={b.title} onChange={(e) => setB({ ...b, title: e.target.value })} />
            </Field>
            <Field label="Start">
              <Input type="datetime-local" value={b.start} onChange={(e) => setB({ ...b, start: e.target.value })} />
            </Field>
            <Field label="End">
              <Input type="datetime-local" value={b.end} onChange={(e) => setB({ ...b, end: e.target.value })} />
            </Field>
            <Field label="Type">
              <Select value={b.booking_type} onChange={(e) => setB({ ...b, booking_type: e.target.value })}>
                <option value="reservation">Reservation</option>
                <option value="maintenance">Maintenance block</option>
              </Select>
            </Field>
            <div className="md:col-span-5">
              <Button size="sm" onClick={book} disabled={b.title.length < 2 || !b.start || !b.end}>
                <Plus className="h-3.5 w-3.5" /> Book slot (conflict-checked)
              </Button>
            </div>
          </div>
        )}
        <div>
          <p className="mb-1 text-xs font-medium text-muted">Equipment</p>
          <div className="flex flex-wrap gap-1">
            {studio.equipment.map((e, i) => (
              <Badge key={i} tone={e.condition === "good" ? "default" : "warning"}>
                {e.qty}× {e.name} ({e.condition})
              </Badge>
            ))}
          </div>
        </div>
        <div>
          <p className="mb-1 text-xs font-medium text-muted">Maintenance log</p>
          {studio.maintenance_log.map((m, i) => (
            <p key={i} className="text-xs">
              {fmtDate(m.date)} - {m.note} <span className="text-muted">({m.by})</span>
            </p>
          ))}
          {admin && (
            <div className="mt-2 flex gap-2">
              <Input placeholder="Add maintenance note" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button size="sm" variant="secondary" onClick={addMaint} disabled={note.length < 2}>
                <Wrench className="h-3.5 w-3.5" /> Log
              </Button>
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}

export default function StudiosPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useApi<Studio[]>("/studios");
  const [open, setOpen] = useState<Studio | null>(null);

  const setStatus = async (s: Studio, status: string) => {
    try {
      await api(`/studios/${s.id}`, { method: "PATCH", body: { status } });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const byBranch = (data || []).reduce<Record<string, Studio[]>>((a, s) => ({ ...a, [s.branch.name]: [...(a[s.branch.name] || []), s] }), {});
  return (
    <div className="space-y-4">
      <PageHeader title="Studios" description="Live occupancy, bookings, equipment and maintenance" />
      <ErrorBox error={error} onRetry={reload} />
      {loading && !data ? (
        <Skeleton className="h-64" />
      ) : !data?.length ? (
        <Card>
          <Empty title="No studios" />
        </Card>
      ) : (
        Object.entries(byBranch).map(([branch, studios]) => (
          <Card key={branch}>
            <CardHeader title={branch} />
            <CardBody className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {studios.map((s) => (
                <div key={s.id} className="rounded-lg border border-border bg-surface-2 p-3">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 font-medium">
                      <DoorOpen className="h-4 w-4 text-primary" /> {s.name}
                    </span>
                    {s.occupied_now ? <Badge tone="danger">In use</Badge> : <StatusBadge status={s.status} />}
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    Capacity {s.capacity} · {s.area_sqft ?? "-"} sq ft · {inr(s.hourly_rate)}/hr
                  </p>
                  {s.occupied_now && (
                    <p className="mt-1 text-xs">
                      Now: {s.occupied_now.title} (until {fmtTime(s.occupied_now.end_at)})
                    </p>
                  )}
                  <div className="mt-3 flex gap-2">
                    <Button size="sm" variant="secondary" onClick={() => setOpen(s)}>
                      Schedule & details
                    </Button>
                    {can("owner", "branch_manager", "receptionist") && (
                      <Select className="h-8 w-36 text-xs" value={s.status} onChange={(e) => setStatus(s, e.target.value)}>
                        <option value="available">Available</option>
                        <option value="maintenance">Maintenance</option>
                        <option value="inactive">Inactive</option>
                      </Select>
                    )}
                  </div>
                </div>
              ))}
            </CardBody>
          </Card>
        ))
      )}
      {open && (
        <DayView
          studio={open}
          onClose={() => {
            setOpen(null);
            reload();
          }}
        />
      )}
    </div>
  );
}
