"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { FileVideo, Upload } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Field, Input, Modal, Progress, Select, Textarea } from "@/components/ui";
import { api, uploadToSignedUrl } from "@/lib/api";
import type { Task } from "@/lib/types";
import { todayIST } from "@/lib/utils";

const MAX_MB = 500;

const schema = z.object({
  task_id: z.string().min(1, "Choose a task"),
  work_date: z.string().min(1),
  work_done: z.string().min(3, "Describe the work completed (min 3 characters)").max(5000),
  completion_pct: z.coerce.number().int().min(0).max(100),
  pending_activities: z.string().max(3000).optional(),
  blockers: z.string().max(3000).optional(),
});
type F = z.input<typeof schema>;
type Out = z.output<typeof schema>;

type UploadUrl = { media_id: string; upload_url: string; headers: Record<string, string>; backend: string };

/** Uploads a video straight to storage via a signed URL; returns the media id. */
export async function uploadVideo(file: File, link: { task_id?: string; submission_id?: string; project_id?: string; event_id?: string }, onProgress: (p: number) => void) {
  if (file.type !== "video/mp4") throw new Error("Only MP4 videos are accepted");
  if (file.size > MAX_MB * 1024 * 1024) throw new Error(`File is larger than ${MAX_MB} MB`);
  const up = await api<UploadUrl>("/media/upload-url", { body: { file_name: file.name, mime_type: file.type, size_bytes: file.size, ...link } });
  await uploadToSignedUrl(up.upload_url, file, up.headers, onProgress);
  await api(`/media/${up.media_id}/complete`, { method: "POST" });
  return up.media_id;
}

export function SubmitUpdateModal({ open, onClose, tasks, defaultTaskId, onDone }: { open: boolean; onClose: () => void; tasks: Task[]; defaultTaskId?: string; onDone?: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [fileErr, setFileErr] = useState("");
  const { register, handleSubmit, formState, reset, watch } = useForm<F, unknown, Out>({
    resolver: zodResolver(schema),
    defaultValues: { task_id: defaultTaskId || "", work_date: todayIST(), completion_pct: 50, work_done: "", pending_activities: "", blockers: "" },
  });
  const pct = watch("completion_pct");

  const pick = (f: File | null) => {
    setFileErr("");
    if (!f) return setFile(null);
    if (f.type !== "video/mp4") return setFileErr("Only MP4 videos are accepted");
    if (f.size > MAX_MB * 1024 * 1024) return setFileErr(`Max ${MAX_MB} MB`);
    setFile(f);
  };

  const onSubmit = async (v: Out) => {
    try {
      const sub = await api<{ id: string }>("/submissions", {
        body: { ...v, pending_activities: v.pending_activities || null, blockers: v.blockers || null },
      });
      if (file) {
        setProgress(0);
        try {
          await uploadVideo(file, { submission_id: sub.id }, setProgress);
        } catch (e) {
          toast.error(`Update saved, but the video upload failed: ${(e as Error).message}. You can re-upload from the task page.`);
          setProgress(null);
          onDone?.();
          onClose();
          return;
        }
      }
      toast.success("Daily update submitted for review");
      reset();
      setFile(null);
      setProgress(null);
      onDone?.();
      onClose();
    } catch (e) {
      setProgress(null);
      toast.error((e as Error).message);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="Submit daily work update" wide>
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4 md:grid-cols-2">
        <Field label="Task" error={formState.errors.task_id?.message} className="md:col-span-2">
          <Select {...register("task_id")}>
            <option value="">Select a task…</option>
            {tasks.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title} {t.project ? `- ${t.project.title}` : ""}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Date" error={formState.errors.work_date?.message}>
          <Input type="date" max={todayIST()} {...register("work_date")} />
        </Field>
        <Field label={`Completion: ${pct ?? 0}%`} error={formState.errors.completion_pct?.message}>
          <input type="range" min={0} max={100} step={5} className="mt-2 w-full accent-primary" {...register("completion_pct")} />
        </Field>
        <Field label="Work completed" error={formState.errors.work_done?.message} className="md:col-span-2">
          <Textarea rows={3} placeholder="e.g. Completed couple entry rehearsal with lifts and spins" {...register("work_done")} />
        </Field>
        <Field label="Pending activities" className="md:col-span-1">
          <Textarea rows={2} {...register("pending_activities")} />
        </Field>
        <Field label="Blockers / issues" className="md:col-span-1">
          <Textarea rows={2} {...register("blockers")} />
        </Field>
        <div className="md:col-span-2">
          <span className="text-xs font-medium text-muted">Video proof (MP4, max {MAX_MB} MB) - uploaded directly to secure storage</span>
          <label className="mt-1 flex cursor-pointer items-center gap-3 rounded-lg border border-dashed border-border bg-surface-2 px-4 py-3 text-sm hover:border-primary">
            {file ? <FileVideo className="h-5 w-5 text-primary" /> : <Upload className="h-5 w-5 text-muted" />}
            <span className="flex-1 truncate">{file ? `${file.name} (${(file.size / 1048576).toFixed(1)} MB)` : "Choose an MP4 file…"}</span>
            <input type="file" accept="video/mp4" className="hidden" onChange={(e) => pick(e.target.files?.[0] || null)} />
          </label>
          {fileErr && <p className="mt-1 text-xs text-danger">{fileErr}</p>}
          {progress !== null && (
            <div className="mt-2 space-y-1">
              <Progress value={progress} />
              <p className="text-xs text-muted">Uploading… {progress}%</p>
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={formState.isSubmitting}>
            Submit update
          </Button>
        </div>
      </form>
    </Modal>
  );
}
