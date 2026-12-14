"use client";

import { CalendarDays, CheckCircle2, ClipboardEdit, ListChecks, Play, Video } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { SubmitUpdateModal } from "@/components/submit-update";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, PageHeader, Progress, Skeleton, Stat, StatusBadge } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { EventItem, Project, Submission, Task } from "@/lib/types";
import { fmtDate, fmtDateTime, fmtTime } from "@/lib/utils";

type WS = {
  today: string;
  my_tasks: Task[];
  todays_work: Task[];
  upcoming_deadlines: Task[];
  completed: Task[];
  pending_approvals: Submission[];
  recent_submissions: Submission[];
  projects: Project[];
  events: EventItem[];
  submitted_today: boolean;
};

function TaskRow({ t, onStart, onSubmit }: { t: Task; onStart: (t: Task) => void; onSubmit: (t: Task) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface-2 px-3 py-2">
      <div className="min-w-0 flex-1">
        <Link href={`/tasks/${t.id}`} className="text-sm font-medium hover:text-primary">
          {t.title}
        </Link>
        <p className="text-xs text-muted">
          {t.project?.title || "No project"} · due {fmtDateTime(t.deadline)}
        </p>
        <div className="mt-1.5 flex items-center gap-2">
          <Progress value={t.approved_pct} className="w-32" />
          <span className="text-xs text-muted">{t.approved_pct}% approved</span>
        </div>
      </div>
      <StatusBadge status={t.status} />
      <Badge tone={t.priority === "critical" || t.priority === "high" ? "warning" : "default"}>{t.priority}</Badge>
      {(t.status === "not_started" || t.status === "overdue" || t.status === "rejected") && (
        <Button size="sm" variant="secondary" onClick={() => onStart(t)}>
          <Play className="h-3.5 w-3.5" /> Start
        </Button>
      )}
      {!["submitted", "under_review", "approved"].includes(t.status) && (
        <Button size="sm" onClick={() => onSubmit(t)}>
          <ClipboardEdit className="h-3.5 w-3.5" /> Update
        </Button>
      )}
    </div>
  );
}

export function Workspace() {
  const { me } = useAuth();
  const { data: d, error, loading, reload } = useApi<WS>("/workspace");
  const [submitFor, setSubmitFor] = useState<string | null>(null);

  const start = async (t: Task) => {
    try {
      await api(`/tasks/${t.id}`, { method: "PATCH", body: { status: "in_progress" } });
      toast.success("Task started");
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !d) return <Skeleton className="h-96" />;
  if (!d) return null;
  const submittable = d.my_tasks.filter((t) => !["submitted", "under_review", "approved"].includes(t.status));

  return (
    <div className="space-y-5">
      <PageHeader
        title={`Hi ${me?.user.full_name.split(" ")[0]}, here's your day`}
        description={fmtDate(d.today)}
        actions={
          <Button onClick={() => setSubmitFor("")} disabled={!submittable.length}>
            <ClipboardEdit className="h-4 w-4" /> Submit daily update
          </Button>
        }
      />
      {!d.submitted_today && submittable.length > 0 && (
        <div className="rounded-lg border border-warning/30 bg-warning/10 px-4 py-3 text-sm text-fg">You have not submitted a work update today.</div>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Open tasks" value={d.my_tasks.length} icon={<ListChecks className="h-4 w-4" />} />
        <Stat label="Due in 7 days" value={d.upcoming_deadlines.length} icon={<CalendarDays className="h-4 w-4" />} />
        <Stat label="Awaiting approval" value={d.pending_approvals.length} icon={<Video className="h-4 w-4" />} />
        <Stat label="Completed" value={d.completed.length} icon={<CheckCircle2 className="h-4 w-4" />} tone="success" />
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader title="Today's work" description="In progress, overdue, or due today" />
          <CardBody className="space-y-2">
            {d.todays_work.length === 0 && <Empty title="Nothing urgent today" />}
            {d.todays_work.map((t) => (
              <TaskRow key={t.id} t={t} onStart={start} onSubmit={(x) => setSubmitFor(x.id)} />
            ))}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="My schedule" description="Assigned events" />
          <CardBody className="space-y-2">
            {d.events.length === 0 && <Empty title="No upcoming events" />}
            {d.events.slice(0, 8).map((e) => (
              <Link key={e.id} href={`/events/${e.id}`} className="block rounded-lg px-2 py-1.5 hover:bg-surface-2">
                <p className="text-sm font-medium">{e.title}</p>
                <p className="text-xs text-muted">
                  {fmtDate(e.start_at)} · {fmtTime(e.start_at)}-{fmtTime(e.end_at)} · {e.studio?.name || e.venue || "-"}
                </p>
              </Link>
            ))}
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader title="All my open tasks" />
        <CardBody className="space-y-2">
          {d.my_tasks.length === 0 && <Empty title="No open tasks" />}
          {d.my_tasks.map((t) => (
            <TaskRow key={t.id} t={t} onStart={start} onSubmit={(x) => setSubmitFor(x.id)} />
          ))}
        </CardBody>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="My recent submissions" />
          <CardBody className="space-y-2">
            {d.recent_submissions.length === 0 && <Empty title="No submissions yet" />}
            {d.recent_submissions.slice(0, 8).map((s) => (
              <div key={s.id} className="flex items-center gap-2 text-sm">
                {s.media.length > 0 && <Video className="h-3.5 w-3.5 text-primary" />}
                <span className="truncate">{s.task?.title}</span>
                <span className="ml-auto text-xs text-muted">{fmtDate(s.work_date)}</span>
                <span className="text-xs tabular-nums">{s.completion_pct}%</span>
                <StatusBadge status={s.status} />
              </div>
            ))}
            {d.recent_submissions.some((s) => s.status === "rejected") && <p className="text-xs text-muted">Rejected updates show the reviewer note on the task page.</p>}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="My projects" />
          <CardBody className="space-y-3">
            {d.projects.length === 0 && <Empty title="No projects" />}
            {d.projects.map((p) => (
              <div key={p.id}>
                <div className="flex justify-between text-sm">
                  <span>{p.title}</span>
                  <span className="text-xs tabular-nums text-muted">{p.progress}%</span>
                </div>
                <Progress value={p.progress} className="mt-1" />
              </div>
            ))}
          </CardBody>
        </Card>
      </div>

      <SubmitUpdateModal open={submitFor !== null} onClose={() => setSubmitFor(null)} tasks={submittable} defaultTaskId={submitFor || undefined} onDone={reload} key={submitFor ?? "x"} />
    </div>
  );
}
