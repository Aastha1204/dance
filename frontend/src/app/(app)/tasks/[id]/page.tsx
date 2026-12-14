"use client";

import { ArrowLeft, ClipboardEdit, MessageSquare, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { SubmitUpdateModal, uploadVideo } from "@/components/submit-update";
import { useLookups } from "@/components/task-form";
import { Avatar, Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Field, Input, Progress, Select, Skeleton, StatusBadge, Textarea } from "@/components/ui";
import { MediaItem } from "@/components/video-player";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Media, Submission, Task } from "@/lib/types";
import { fmtDate, fmtDateTime, isoToLocalInput, label, localInputToIso, timeAgo } from "@/lib/utils";

type TaskDetail = Task & {
  comments: { id: string; author: { id: string; name: string } | null; body: string; created_at: string }[];
  submissions: Submission[];
  attachments: Media[];
  assignees: { id: string; name: string }[];
  history: { at: string; by: string; action: string; detail: string | null }[];
  can_edit: boolean;
  can_submit: boolean;
};

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data: t, error, loading, reload } = useApi<TaskDetail>(`/tasks/${id}`);
  const { data: lk } = useLookups();
  const [comment, setComment] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [edit, setEdit] = useState<Record<string, string>>({});
  const [progress, setProgress] = useState<number | null>(null);

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !t) return <Skeleton className="h-96" />;
  if (!t) return null;

  const patch = async (body: Record<string, unknown>) => {
    try {
      await api(`/tasks/${t.id}`, { method: "PATCH", body });
      toast.success("Task updated");
      setEdit({});
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const addComment = async () => {
    if (!comment.trim()) return;
    try {
      await api(`/tasks/${t.id}/comments`, { body: { body: comment } });
      setComment("");
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const remove = async () => {
    if (!confirm("Delete this task? It will be archived (soft delete) and can be restored by an administrator.")) return;
    try {
      await api(`/tasks/${t.id}`, { method: "DELETE" });
      toast.success("Task archived");
      router.push("/tasks");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const attach = async (file: File | null) => {
    if (!file) return;
    setProgress(0);
    try {
      await uploadVideo(file, { task_id: t.id }, setProgress);
      toast.success("Video uploaded");
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setProgress(null);
    }
  };
  const people = (lk?.people || []).filter((p) => p.branch_id === t.branch?.id);

  return (
    <div className="space-y-5">
      <Link href="/tasks" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Tasks
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold">{t.title}</h1>
            <StatusBadge status={t.status} />
            <StatusBadge status={t.priority} />
          </div>
          <p className="mt-1 text-sm text-muted">
            {t.project ? (
              <Link href={`/projects/${t.project.id}`} className="hover:text-primary">
                {t.project.title}
              </Link>
            ) : (
              "Standalone task"
            )}{" "}
            · {t.branch?.name} {t.department ? `· ${t.department.name}` : ""}
          </p>
        </div>
        <div className="flex gap-2">
          {t.can_submit && (
            <Button onClick={() => setSubmitting(true)}>
              <ClipboardEdit className="h-4 w-4" /> Submit update
            </Button>
          )}
          {t.can_edit && (
            <Button variant="danger" size="icon" onClick={remove} title="Archive task">
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <CardHeader title="Details" />
            <CardBody className="space-y-4">
              <p className="whitespace-pre-wrap text-sm">{t.description || <span className="text-muted">No description</span>}</p>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="text-xs text-muted">Approved progress (counts toward project)</p>
                  <div className="mt-1 flex items-center gap-2">
                    <Progress value={t.approved_pct} />
                    <span className="text-sm tabular-nums">{t.approved_pct}%</span>
                  </div>
                </div>
                <div>
                  <p className="text-xs text-muted">Last reported by employee</p>
                  <div className="mt-1 flex items-center gap-2">
                    <Progress value={t.completion_pct} tone="warning" />
                    <span className="text-sm tabular-nums">{t.completion_pct}%</span>
                  </div>
                </div>
              </div>
              {t.can_edit && (
                <div className="grid gap-3 border-t border-border pt-4 sm:grid-cols-4">
                  <Field label="Assignee">
                    <Select value={edit.assignee_id ?? t.assignee?.id ?? ""} onChange={(e) => setEdit({ ...edit, assignee_id: e.target.value })}>
                      <option value="">Unassigned</option>
                      {people.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Priority">
                    <Select value={edit.priority ?? t.priority} onChange={(e) => setEdit({ ...edit, priority: e.target.value })}>
                      {["low", "medium", "high", "critical"].map((p) => (
                        <option key={p}>{p}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Deadline (IST)">
                    <Input type="datetime-local" value={edit.deadline ?? isoToLocalInput(t.deadline)} onChange={(e) => setEdit({ ...edit, deadline: e.target.value })} />
                  </Field>
                  <Field label="Status">
                    <Select value={edit.status ?? t.status} onChange={(e) => setEdit({ ...edit, status: e.target.value })}>
                      {["not_started", "in_progress", "rejected", "overdue", t.status].filter((v, i, a) => a.indexOf(v) === i).map((s) => (
                        <option key={s} value={s}>
                          {label(s)}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  {Object.keys(edit).length > 0 && (
                    <div className="flex gap-2 sm:col-span-4">
                      <Button
                        size="sm"
                        onClick={() =>
                          patch({
                            ...(edit.assignee_id !== undefined && { assignee_id: edit.assignee_id || null }),
                            ...(edit.priority && { priority: edit.priority }),
                            ...(edit.deadline !== undefined && { deadline: localInputToIso(edit.deadline) }),
                            ...(edit.status && edit.status !== t.status && { status: edit.status }),
                          })
                        }
                      >
                        Save changes
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setEdit({})}>
                        Discard
                      </Button>
                    </div>
                  )}
                </div>
              )}
              {!t.can_edit && t.can_submit && ["not_started", "rejected", "overdue"].includes(t.status) && (
                <Button size="sm" variant="secondary" onClick={() => patch({ status: "in_progress" })}>
                  Mark in progress
                </Button>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Submissions" description="Each update is reviewed by the department head or task manager" />
            <CardBody className="space-y-3">
              {t.submissions.length === 0 && <Empty title="No submissions yet" />}
              {t.submissions.map((s) => (
                <div key={s.id} className="rounded-lg border border-border bg-surface-2 p-3">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <Avatar name={s.submitted_by?.name} className="h-6 w-6 text-[10px]" />
                    <span className="font-medium">{s.submitted_by?.name}</span>
                    <span className="text-muted">{fmtDate(s.work_date)}</span>
                    <Badge tone="primary">{s.completion_pct}%</Badge>
                    <StatusBadge status={s.status} className="ml-auto" />
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm">{s.work_done}</p>
                  {s.pending_activities && <p className="mt-1 text-xs text-muted">Pending: {s.pending_activities}</p>}
                  {s.blockers && <p className="mt-1 text-xs text-fg">Blockers: {s.blockers}</p>}
                  {s.review_note && (
                    <p className="mt-2 rounded border-l-2 border-primary bg-surface px-2 py-1 text-xs">
                      <span className="font-medium">{s.reviewer?.name}:</span> {s.review_note}
                    </p>
                  )}
                  <div className="mt-2 space-y-2">
                    {s.media.map((m) => (
                      <MediaItem key={m.id} m={m} />
                    ))}
                  </div>
                  {s.status !== "approved" && s.status !== "rejected" && (
                    <Link href={`/submissions?open=${s.id}`} className="mt-2 inline-block text-xs text-primary hover:underline">
                      Open in review queue →
                    </Link>
                  )}
                </div>
              ))}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Comments" />
            <CardBody className="space-y-3">
              {t.comments.length === 0 && <p className="text-sm text-muted">No comments yet.</p>}
              {t.comments.map((c) => (
                <div key={c.id} className="flex gap-2">
                  <Avatar name={c.author?.name} className="h-6 w-6 text-[10px]" />
                  <div>
                    <p className="text-xs">
                      <span className="font-medium">{c.author?.name}</span> <span className="text-muted">{timeAgo(c.created_at)}</span>
                    </p>
                    <p className="whitespace-pre-wrap text-sm">{c.body}</p>
                  </div>
                </div>
              ))}
              <div className="flex gap-2">
                <Textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Write a comment…" />
                <Button onClick={addComment} disabled={!comment.trim()}>
                  <MessageSquare className="h-4 w-4" />
                </Button>
              </div>
            </CardBody>
          </Card>
        </div>

        <div className="space-y-5">
          <Card>
            <CardHeader title="People & dates" />
            <CardBody className="space-y-2 text-sm">
              <Row k="Assignee" v={t.assignee?.name || "Unassigned"} />
              {t.assignees.length > 1 && <Row k="Also assigned" v={t.assignees.filter((a) => a.id !== t.assignee?.id).map((a) => a.name).join(", ")} />}
              <Row k="Manager" v={t.manager?.name || "-"} />
              <Row k="Start" v={fmtDate(t.start_date)} />
              <Row k="Deadline" v={fmtDateTime(t.deadline)} />
              <Row k="Weight" v={String(t.weight)} />
              <Row k="Created" v={fmtDateTime(t.created_at)} />
            </CardBody>
          </Card>
          <Card>
            <CardHeader
              title="Attachments"
              action={
                (t.can_edit || t.can_submit) && (
                  <label className="cursor-pointer text-xs text-primary hover:underline">
                    <Upload className="mr-1 inline h-3 w-3" />
                    Upload MP4
                    <input type="file" accept="video/mp4" className="hidden" onChange={(e) => attach(e.target.files?.[0] || null)} />
                  </label>
                )
              }
            />
            <CardBody className="space-y-2">
              {progress !== null && <Progress value={progress} />}
              {t.attachments.length === 0 && progress === null && <p className="text-sm text-muted">No files.</p>}
              {t.attachments.map((m) => (
                <MediaItem key={m.id} m={m} />
              ))}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="History" />
            <CardBody className="max-h-96 space-y-2 overflow-y-auto">
              {[...t.history].reverse().map((h, i) => (
                <div key={i} className="border-l-2 border-border pl-3 text-xs">
                  <p>
                    <span className="font-medium">{h.by}</span> <span className="text-muted">{label(h.action)}</span>
                  </p>
                  {h.detail && <p className="text-muted">{h.detail}</p>}
                  <p className="text-muted/70">{fmtDateTime(h.at)}</p>
                </div>
              ))}
            </CardBody>
          </Card>
        </div>
      </div>
      {submitting && <SubmitUpdateModal open onClose={() => setSubmitting(false)} tasks={[t]} defaultTaskId={t.id} onDone={reload} />}
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3">
      <span className="text-muted">{k}</span>
      <span className="text-right">{v}</span>
    </div>
  );
}
