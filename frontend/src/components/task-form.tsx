"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button, Field, Input, Modal, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Lookups } from "@/lib/types";
import { localInputToIso } from "@/lib/utils";

const schema = z
  .object({
    title: z.string().min(2, "Title is required").max(200),
    description: z.string().optional(),
    project_id: z.string().optional(),
    branch_id: z.string().optional(),
    department_id: z.string().optional(),
    assignee_id: z.string().optional(),
    priority: z.enum(["low", "medium", "high", "critical"]),
    deadline: z.string().optional(),
    weight: z.coerce.number().int().min(1).max(10),
  })
  .refine((v) => v.project_id || v.branch_id, { message: "Choose a project or a branch", path: ["branch_id"] });
type F = z.input<typeof schema>;
type Out = z.output<typeof schema>;

export function useLookups() {
  return useApi<Lookups>("/lookups");
}

export function TaskFormModal({ open, onClose, onDone, projectId }: { open: boolean; onClose: () => void; onDone?: () => void; projectId?: string }) {
  const { data: lk } = useLookups();
  const { register, handleSubmit, formState, watch, reset } = useForm<F, unknown, Out>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", priority: "medium", weight: 1, project_id: projectId || "" },
  });
  const pid = watch("project_id");
  const bid = watch("branch_id");
  const project = lk?.projects.find((p) => p.id === pid);
  const branchId = project?.branch_id || bid;
  const people = (lk?.people || []).filter((p) => !branchId || p.branch_id === branchId);

  const onSubmit = async (v: Out) => {
    try {
      await api("/tasks", {
        body: {
          title: v.title,
          description: v.description || null,
          project_id: v.project_id || null,
          branch_id: v.project_id ? null : v.branch_id || null,
          department_id: v.project_id ? null : v.department_id || null,
          assignee_id: v.assignee_id || null,
          priority: v.priority,
          deadline: v.deadline ? localInputToIso(v.deadline) : null,
          weight: v.weight,
        },
      });
      toast.success("Task created and assignee notified");
      reset();
      onDone?.();
      onClose();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title="New task" wide>
      <form onSubmit={handleSubmit(onSubmit)} className="grid gap-4 md:grid-cols-2">
        <Field label="Title" error={formState.errors.title?.message} className="md:col-span-2">
          <Input {...register("title")} placeholder="e.g. Couple entry rehearsal" />
        </Field>
        <Field label="Description" className="md:col-span-2">
          <Textarea rows={2} {...register("description")} />
        </Field>
        <Field label="Project" hint="Branch and department come from the project">
          <Select {...register("project_id")} disabled={!!projectId}>
            <option value="">No project (standalone task)</option>
            {lk?.projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </Select>
        </Field>
        {!pid ? (
          <>
            <Field label="Branch" error={formState.errors.branch_id?.message}>
              <Select {...register("branch_id")}>
                <option value="">Select…</option>
                {lk?.branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Department">
              <Select {...register("department_id")}>
                <option value="">None</option>
                {lk?.departments
                  .filter((d) => !bid || d.branch_id === bid)
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
              </Select>
            </Field>
          </>
        ) : (
          <div />
        )}
        <Field label="Assignee">
          <Select {...register("assignee_id")}>
            <option value="">Unassigned</option>
            {people.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} {p.job_title ? `(${p.job_title})` : ""}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Priority">
          <Select {...register("priority")}>
            {["low", "medium", "high", "critical"].map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Deadline (IST)">
          <Input type="datetime-local" {...register("deadline")} />
        </Field>
        <Field label="Weight (1-10)" hint="Share of project progress" error={formState.errors.weight?.message}>
          <Input type="number" min={1} max={10} {...register("weight")} />
        </Field>
        <div className="flex justify-end gap-2 md:col-span-2">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={formState.isSubmitting}>
            Create task
          </Button>
        </div>
      </form>
    </Modal>
  );
}
