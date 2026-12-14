"use client";

import { Check, Video, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { toast } from "sonner";
import { Avatar, Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Field, PageHeader, Pager, Skeleton, StatusBadge, Tabs, Textarea } from "@/components/ui";
import { MediaItem } from "@/components/video-player";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page, Submission } from "@/lib/types";
import { cn, fmtDate, fmtDateTime, timeAgo } from "@/lib/utils";

function Inner() {
  const sp = useSearchParams();
  const { me } = useAuth();
  const [status, setStatus] = useState(sp.get("status") || (me?.role === "employee" ? "" : "pending"));
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<string | null>(sp.get("open"));
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const { data, error, loading, reload } = useApi<Page<Submission>>("/submissions", { status, page, page_size: 20 });
  const detail = useApi<Submission & { can_review: boolean }>(sel ? `/submissions/${sel}` : null);

  useEffect(() => {
    setNote("");
  }, [sel]);

  const review = async (decision: "approve" | "reject") => {
    if (!sel) return;
    if (decision === "reject" && !note.trim()) return toast.error("Add a note explaining what needs to change");
    setBusy(true);
    try {
      const r = await api<{ task_status: string; task_approved_pct: number; project_progress: number | null }>(`/submissions/${sel}/review`, { body: { decision, note: note || null } });
      toast.success(decision === "approve" ? `Approved - task now ${r.task_approved_pct}%${r.project_progress !== null ? `, project ${r.project_progress}%` : ""}` : "Rejected - employee notified with your note");
      detail.reload();
      reload();
      window.dispatchEvent(new Event("df:refresh"));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const startReview = async () => {
    if (!sel) return;
    try {
      await api(`/submissions/${sel}/start-review`, { method: "POST" });
      detail.reload();
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const s = detail.data;
  return (
    <div className="space-y-4">
      <PageHeader title="Submissions" description="Daily work updates and video proof. Approving a submission updates task and project progress." />
      <Tabs
        value={status}
        onChange={(v) => { setStatus(v); setPage(1); }}
        tabs={[
          { value: "pending", label: "Pending review" },
          { value: "approved", label: "Approved" },
          { value: "rejected", label: "Rejected" },
          { value: "", label: "All" },
        ]}
      />
      <ErrorBox error={error} onRetry={reload} />
      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          {loading && !data ? (
            <Skeleton className="m-4 h-64" />
          ) : data?.items.length === 0 ? (
            <Empty title="Nothing here" description={status === "pending" ? "All submissions have been reviewed." : undefined} />
          ) : (
            <div className="divide-y divide-border">
              {data?.items.map((x) => (
                <button key={x.id} onClick={() => setSel(x.id)} className={cn("flex w-full cursor-pointer items-start gap-3 px-4 py-3 text-left hover:bg-surface-2", sel === x.id && "bg-primary/10")}>
                  <Avatar name={x.submitted_by?.name} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{x.task?.title}</p>
                    <p className="text-xs text-muted">
                      {x.submitted_by?.name} · {fmtDate(x.work_date)} · {timeAgo(x.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <StatusBadge status={x.status} />
                    <div className="flex items-center gap-1">
                      {x.media.length > 0 && <Video className="h-3.5 w-3.5 text-primary" />}
                      <span className="text-xs tabular-nums">{x.completion_pct}%</span>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
          {data && data.total > 20 && <Pager page={page} pageSize={20} total={data.total} onPage={setPage} />}
        </Card>

        <Card className="lg:col-span-3">
          {!sel ? (
            <Empty title="Select a submission" description="Review the update and the video proof, then approve or reject." />
          ) : detail.loading && !s ? (
            <Skeleton className="m-4 h-64" />
          ) : s ? (
            <>
              <CardHeader
                title={
                  <Link href={`/tasks/${s.task?.id}`} className="hover:text-primary">
                    {s.task?.title}
                  </Link>
                }
                description={`${s.submitted_by?.name} · work date ${fmtDate(s.work_date)} · submitted ${fmtDateTime(s.created_at)}`}
                action={<StatusBadge status={s.status} />}
              />
              <CardBody className="space-y-4">
                <div className="flex gap-3">
                  <Badge tone="primary">Reported {s.completion_pct}%</Badge>
                  <Badge>Currently approved {s.task?.approved_pct}%</Badge>
                </div>
                <div>
                  <p className="text-xs text-muted">Work completed</p>
                  <p className="whitespace-pre-wrap text-sm">{s.work_done}</p>
                </div>
                {s.pending_activities && (
                  <div>
                    <p className="text-xs text-muted">Pending activities</p>
                    <p className="whitespace-pre-wrap text-sm">{s.pending_activities}</p>
                  </div>
                )}
                {s.blockers && (
                  <div>
                    <p className="text-xs text-muted">Blockers</p>
                    <p className="whitespace-pre-wrap text-sm text-fg">{s.blockers}</p>
                  </div>
                )}
                <div className="space-y-2">
                  <p className="text-xs text-muted">Video proof ({s.media.length})</p>
                  {s.media.length === 0 && <p className="text-sm text-muted">No video attached.</p>}
                  {s.media.map((m) => (
                    <MediaItem key={m.id} m={m} />
                  ))}
                </div>
                {s.review_note && (
                  <div className="rounded-lg border-l-2 border-primary bg-surface-2 px-3 py-2 text-sm">
                    <p className="text-xs text-muted">
                      Review by {s.reviewer?.name} · {fmtDateTime(s.reviewed_at)}
                    </p>
                    {s.review_note}
                  </div>
                )}
                {s.can_review ? (
                  <div className="space-y-3 border-t border-border pt-4">
                    {s.status === "submitted" && (
                      <Button size="sm" variant="secondary" onClick={startReview}>
                        Mark as under review
                      </Button>
                    )}
                    <Field label="Review note" hint="Required when rejecting; shared with the employee">
                      <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Lovely transitions. Tighten the final lift." />
                    </Field>
                    <div className="flex gap-2">
                      <Button variant="success" onClick={() => review("approve")} loading={busy}>
                        <Check className="h-4 w-4" /> Approve {s.completion_pct}%
                      </Button>
                      <Button variant="danger" onClick={() => review("reject")} loading={busy}>
                        <X className="h-4 w-4" /> Reject
                      </Button>
                    </div>
                  </div>
                ) : (
                  ["submitted", "under_review"].includes(s.status) && (
                    <p className="border-t border-border pt-3 text-xs text-muted">
                      {s.submitted_by?.id === me?.user.id ? "You cannot review your own submission." : "Only the task manager or the department head can review this submission."}
                    </p>
                  )
                )}
              </CardBody>
            </>
          ) : (
            <ErrorBox error={detail.error} />
          )}
        </Card>
      </div>
    </div>
  );
}

export default function SubmissionsPage() {
  return (
    <Suspense>
      <Inner />
    </Suspense>
  );
}
