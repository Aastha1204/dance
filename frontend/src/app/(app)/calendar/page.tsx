"use client";

import type { DatesSetArg, EventClickArg } from "@fullcalendar/core";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin, { type DateClickArg } from "@fullcalendar/interaction";
import luxonPlugin from "@fullcalendar/luxon3";
import FullCalendar from "@fullcalendar/react";
import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { EventFormModal } from "@/components/event-form";
import { UpcomingList } from "@/components/upcoming-list";
import { Button, Card, CardHeader, ErrorBox, PageHeader } from "@/components/ui";
import { MANAGERS, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { EventItem } from "@/lib/types";
import { EVENT_COLORS, isoToLocalInput } from "@/lib/utils";

export default function CalendarPage() {
  const router = useRouter();
  const { can } = useAuth();
  const [range, setRange] = useState<{ start: string; end: string } | null>(null);
  const [creating, setCreating] = useState<string | null>(null);
  const { data, error, reload } = useApi<EventItem[]>(range ? "/events" : null, { ...range });

  const events = (data || [])
    .filter((e) => e.status !== "cancelled")
    .map((e) => ({ id: e.id, title: e.title, start: e.start_at, end: e.end_at, color: EVENT_COLORS[e.category] || "#7c5cc4", textColor: "#fff", display: "block" }));

  return (
    <div className="mx-auto max-w-5xl space-y-5">
      <PageHeader
        title="Calendar"
        description="All your schedules. Speak with the mic button to add one."
        actions={
          can(...MANAGERS) && (
            <Button onClick={() => setCreating("")}>
              <Plus className="h-4 w-4" /> Add
            </Button>
          )
        }
      />
      <ErrorBox error={error} onRetry={reload} />
      <Card className="p-3">
        <FullCalendar
          plugins={[luxonPlugin, dayGridPlugin, interactionPlugin]}
          initialView="dayGridMonth"
          headerToolbar={{ left: "prev", center: "title", right: "next" }}
          timeZone="Asia/Kolkata"
          height="auto"
          firstDay={1}
          dayMaxEvents={2}
          events={events}
          datesSet={(a: DatesSetArg) => setRange({ start: a.start.toISOString(), end: a.end.toISOString() })}
          eventClick={(a: EventClickArg) => router.push(`/events/${a.event.id}`)}
          dateClick={(a: DateClickArg) => can(...MANAGERS) && setCreating(isoToLocalInput(a.date.toISOString()))}
        />
      </Card>
      <Card>
        <CardHeader title="Coming up" />
        <UpcomingList limit={10} />
      </Card>
      {creating !== null && <EventFormModal open onClose={() => setCreating(null)} onDone={reload} defaultStart={creating || undefined} />}
    </div>
  );
}
