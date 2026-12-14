"use client";

import { ArrowLeft, CheckCircle2, Circle, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { EventFormModal } from "@/components/event-form";
import { Avatar, Badge, Button, Card, CardBody, CardHeader, ErrorBox, Input, Skeleton, StatusBadge } from "@/components/ui";
import { MediaItem } from "@/components/video-player";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { EventItem, Media } from "@/lib/types";
import { EVENT_COLORS, fmtDate, fmtDateTime, fmtTime, inr, label } from "@/lib/utils";

type ED = EventItem & { attachments: Media[]; series: { id: string; start_at: string; status: string }[]; can_edit: boolean };

export default function EventDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: e, error, loading, reload } = useApi<ED>(`/events/${id}`);
  const [editing, setEditing] = useState(false);
  const [ms, setMs] = useState({ title: "", due: "" });

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !e) return <Skeleton className="h-96" />;
  if (!e) return null;
  const isSeries = !!(e.parent_event_id || e.recurrence);

  const del = async (series: boolean) => {
    if (!confirm(series ? "Cancel this and all future occurrences?" : "Delete this event?")) return;
    try {
      await api(`/events/${e.id}`, { method: "DELETE", query: { series } });
      toast.success("Event removed and studio booking released");
      router.push("/events");
    } catch (err) {
      toast.error((err as Error).message);
    }
  };
  const addMilestone = async () => {
    try {
      await api(`/events/${e.id}/milestones`, { body: { title: ms.title, due_date: ms.due || null } });
      setMs({ title: "", due: "" });
      reload();
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  return (
    <div className="space-y-5">
      <Link href="/events" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Calendar
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="h-3 w-3 rounded-sm" style={{ background: EVENT_COLORS[e.category] }} />
            <span className="font-mono text-xs text-muted">{e.code}</span>
            <StatusBadge status={e.status} />
            <StatusBadge status={e.priority} />
            {isSeries && <Badge tone="info">Recurring</Badge>}
          </div>
          <h1 className="mt-1 text-xl font-semibold">{e.title}</h1>
          <p className="text-sm text-muted">
            {label(e.category)} · {e.branch?.name} {e.department ? `· ${e.department.name}` : ""}
          </p>
        </div>
        {e.can_edit && (
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setEditing(true)}>
              <Pencil className="h-4 w-4" /> Edit
            </Button>
            <Button variant="danger" onClick={() => del(false)}>
              <Trash2 className="h-4 w-4" /> Delete
            </Button>
            {isSeries && (
              <Button variant="danger" onClick={() => del(true)}>
                Cancel series
              </Button>
            )}
          </div>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Schedule" />
          <CardBody className="grid gap-4 text-sm sm:grid-cols-2">
            <div>
              <p className="text-xs text-muted">When</p>
              <p className="font-medium">{fmtDate(e.start_at)}</p>
              <p>
                {fmtTime(e.start_at)} - {fmtTime(e.end_at)} IST
              </p>
            </div>
            <div>
              <p className="text-xs text-muted">Where</p>
              <p className="font-medium">{e.studio?.name || "No studio"}</p>
              <p>{e.venue || "-"}</p>
            </div>
            <div>
              <p className="text-xs text-muted">Client</p>
              <p>{e.client_name || "-"}</p>
            </div>
            <div>
              <p className="text-xs text-muted">Budget</p>
              <p>{inr(e.budget)}</p>
            </div>
            {e.project_id && (
              <div>
                <p className="text-xs text-muted">Project</p>
                <Link href={`/projects/${e.project_id}`} className="text-primary hover:underline">
                  Open project →
                </Link>
              </div>
            )}
            {e.deadline && (
              <div>
                <p className="text-xs text-muted">Deadline</p>
                <p>{fmtDateTime(e.deadline)}</p>
              </div>
            )}
            {e.description && <p className="whitespace-pre-wrap sm:col-span-2">{e.description}</p>}
          </CardBody>
        </Card>
        <div className="space-y-5">
          <Card>
            <CardHeader title={`Assigned (${e.assignees.length})`} />
            <CardBody className="space-y-2">
              {e.assignees.length === 0 && <p className="text-sm text-muted">Nobody assigned.</p>}
              {e.assignees.map((a) => (
                <div key={a.id} className="flex items-center gap-2 text-sm">
                  <Avatar name={a.name} className="h-6 w-6 text-[10px]" />
                  {a.name}
                  <Badge className="ml-auto">{a.role}</Badge>
                </div>
              ))}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Milestones" />
            <CardBody className="space-y-2">
              {e.milestones.length === 0 && <p className="text-sm text-muted">None.</p>}
              {e.milestones.map((m) => (
                <div key={m.id} className="flex items-center gap-2 text-sm">
                  {m.status === "done" ? <CheckCircle2 className="h-4 w-4 text-fg" /> : <Circle className="h-4 w-4 text-muted" />}
                  {m.title}
                  <span className="ml-auto text-xs text-muted">{fmtDateTime(m.due_at)}</span>
                </div>
              ))}
              {e.can_edit && (
                <div className="flex gap-2 pt-1">
                  <Input placeholder="Milestone" value={ms.title} onChange={(x) => setMs({ ...ms, title: x.target.value })} />
                  <Input type="date" className="w-36" value={ms.due} onChange={(x) => setMs({ ...ms, due: x.target.value })} />
                  <Button size="icon" disabled={ms.title.length < 2} onClick={addMilestone}>
                    <Plus className="h-4 w-4" />
                  </Button>
                </div>
              )}
            </CardBody>
          </Card>
          {e.attachments.length > 0 && (
            <Card>
              <CardHeader title="Attachments" />
              <CardBody className="space-y-2">
                {e.attachments.map((m) => (
                  <MediaItem key={m.id} m={m} />
                ))}
              </CardBody>
            </Card>
          )}
          {e.series.length > 0 && (
            <Card>
              <CardHeader title={`Series (${e.series.length})`} />
              <CardBody className="max-h-64 space-y-1 overflow-y-auto">
                {e.series.map((s) => (
                  <Link key={s.id} href={`/events/${s.id}`} className={`flex justify-between rounded px-2 py-1 text-sm hover:bg-surface-2 ${s.id === e.id ? "bg-primary/10" : ""}`}>
                    <span>{fmtDateTime(s.start_at)}</span>
                    <StatusBadge status={s.status} />
                  </Link>
                ))}
              </CardBody>
            </Card>
          )}
        </div>
      </div>
      {editing && (
        <EventFormModal
          open
          initial={e}
          onClose={() => setEditing(false)}
          onDone={() => {
            reload();
          }}
        />
      )}
    </div>
  );
}
