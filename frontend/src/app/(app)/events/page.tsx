"use client";

import type { DatesSetArg, EventClickArg } from "@fullcalendar/core";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin, { type DateClickArg } from "@fullcalendar/interaction";
import listPlugin from "@fullcalendar/list";
import luxonPlugin from "@fullcalendar/luxon3";
import FullCalendar from "@fullcalendar/react";
import timeGridPlugin from "@fullcalendar/timegrid";
import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { EVENT_CATS, EventFormModal } from "@/components/event-form";
import { useLookups } from "@/components/task-form";
import { Button, Card, ErrorBox, PageHeader, Select } from "@/components/ui";
import { MANAGERS, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { EventItem } from "@/lib/types";
import { EVENT_COLORS, isoToLocalInput, label } from "@/lib/utils";

export default function EventsPage() {
  const router = useRouter();
  const { can } = useAuth();
  const { data: lk } = useLookups();
  const [range, setRange] = useState<{ start: string; end: string } | null>(null);
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [department, setDepartment] = useState("");
  const [assignee, setAssignee] = useState("");
  const [creating, setCreating] = useState<string | null>(null);
  const { data, error, reload } = useApi<EventItem[]>(range ? "/events" : null, {
    ...range,
    category,
    status,
    department_id: department,
    assignee_id: assignee,
  });

  const events = (data || []).map((e) => ({
    id: e.id,
    title: e.title,
    start: e.start_at,
    end: e.end_at,
    backgroundColor: e.status === "cancelled" ? "#404040" : EVENT_COLORS[e.category] || "#7c5cc4",
    textColor: "#fff",
    classNames: e.status === "cancelled" ? ["line-through", "opacity-60"] : [],
    extendedProps: e,
  }));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Events & calendar"
        description="Weddings, rehearsals, shoots, classes and bookings across branches (times in IST)"
        actions={
          can(...MANAGERS) && (
            <Button onClick={() => setCreating("")}>
              <Plus className="h-4 w-4" /> Schedule event
            </Button>
          )
        }
      />
      <div className="flex flex-wrap gap-2">
        <Select className="w-48" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {EVENT_CATS.map((c) => (
            <option key={c} value={c}>
              {label(c)}
            </option>
          ))}
        </Select>
        <Select className="w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          {["scheduled", "confirmed", "in_progress", "completed", "cancelled"].map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </Select>
        <Select className="w-48" value={department} onChange={(e) => setDepartment(e.target.value)}>
          <option value="">All departments</option>
          {lk?.departments.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name} ({lk.branches.find((b) => b.id === d.branch_id)?.name})
            </option>
          ))}
        </Select>
        <Select className="w-48" value={assignee} onChange={(e) => setAssignee(e.target.value)}>
          <option value="">Anyone</option>
          {lk?.people.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {Object.entries(EVENT_COLORS).map(([k, c]) => (
            <span key={k} className="flex items-center gap-1 text-[11px] text-muted">
              <span className="h-2.5 w-2.5 rounded-sm" style={{ background: c }} />
              {label(k)}
            </span>
          ))}
        </div>
      </div>
      <ErrorBox error={error} onRetry={reload} />
      <Card className="p-3">
        <FullCalendar
          plugins={[luxonPlugin, dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin]}
          initialView="timeGridWeek"
          headerToolbar={{ left: "prev,next today", center: "title", right: "timeGridDay,timeGridWeek,dayGridMonth,listWeek" }}
          buttonText={{ today: "Today", day: "Day", week: "Week", month: "Month", list: "List" }}
          timeZone="Asia/Kolkata"
          height="auto"
          slotMinTime="06:00:00"
          slotMaxTime="23:00:00"
          nowIndicator
          firstDay={1}
          events={events}
          datesSet={(a: DatesSetArg) => setRange({ start: a.start.toISOString(), end: a.end.toISOString() })}
          eventClick={(a: EventClickArg) => router.push(`/events/${a.event.id}`)}
          dateClick={(a: DateClickArg) => can(...MANAGERS) && setCreating(isoToLocalInput(a.date.toISOString()))}
        />
      </Card>
      {creating !== null && <EventFormModal open onClose={() => setCreating(null)} onDone={reload} defaultStart={creating || undefined} />}
    </div>
  );
}
