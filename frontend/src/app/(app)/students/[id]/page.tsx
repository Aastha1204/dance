"use client";

import { ArrowLeft, Plus, Printer, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { toast } from "sonner";
import { Button, Card, CardBody, CardHeader, ErrorBox, Field, Input, Modal, Select, Skeleton, StatusBadge, Table, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Batch, Student } from "@/lib/types";
import { fmtDate, fmtTime, inr, label, todayIST } from "@/lib/utils";

type SD = Student & {
  qr_token: string;
  memberships: { id: string; plan_name: string; start_date: string; end_date: string; fee_amount: number; status: string }[];
  payments: { id: string; amount: number; category: string; paid_on: string | null; due_on: string | null; method: string | null; status: string }[];
  attendance: { id: string; batch: { id: string; name: string }; session_date: string; status: string; source: string; check_in_at: string | null }[];
  attendance_pct: number | null;
};

export default function StudentDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: s, error, loading, reload } = useApi<SD>(`/students/${id}`);
  const batches = useApi<Batch[]>("/batches");
  const [enroll, setEnroll] = useState("");
  const [mem, setMem] = useState<null | { plan_name: string; start_date: string; end_date: string; fee_amount: string; paid: boolean }>(null);
  const [payMethod, setPayMethod] = useState("upi");

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !s) return <Skeleton className="h-96" />;
  if (!s) return null;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast.success(ok);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const printCard = () => {
    const svg = document.getElementById("qr-card")?.outerHTML || "";
    const w = window.open("", "_blank", "width=420,height=560");
    if (!w) return;
    w.document.write(`<html><head><title>${s.full_name} - QR</title></head><body style="font-family:sans-serif;text-align:center;padding:24px">
      <h2 style="margin:0">${s.full_name.replace(/</g, "&lt;")}</h2><p style="color:#555">${(s.branch?.name || "").replace(/</g, "&lt;")}</p>${svg}
      <p style="font-size:11px;color:#777">Show this code at reception to check in</p><script>window.print()</script></body></html>`);
    w.document.close();
  };

  return (
    <div className="space-y-5">
      <Link href="/students" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" /> Students
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-xl font-semibold">{s.full_name}</h1>
            <StatusBadge status={s.status} />
          </div>
          <p className="text-sm text-muted">
            {s.branch?.name} · joined {fmtDate(s.joined_on)} · {s.phone || "no phone"} {s.email ? `· ${s.email}` : ""}
          </p>
          {s.parent_name || s.parent_phone ? (
            <p className="text-sm text-muted">
              Parent: {s.parent_name || "-"} {s.parent_phone}
            </p>
          ) : null}
        </div>
        <Button
          variant={s.status === "active" ? "secondary" : "success"}
          onClick={() => run(() => api(`/students/${s.id}`, { method: "PATCH", body: { status: s.status === "active" ? "inactive" : "active" } }), "Status updated")}
        >
          {s.status === "active" ? "Mark inactive" : "Reactivate"}
        </Button>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <Card>
          <CardHeader
            title="Attendance QR card"
            action={
              <div className="flex gap-1">
                <Button size="sm" variant="ghost" onClick={printCard} title="Print">
                  <Printer className="h-4 w-4" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  title="Regenerate (invalidates the old card)"
                  onClick={() => confirm("Regenerate the QR code? The old card will stop working.") && run(() => api(`/students/${s.id}/regenerate-qr`, { method: "POST" }), "New QR code issued")}
                >
                  <RefreshCw className="h-4 w-4" />
                </Button>
              </div>
            }
          />
          <CardBody className="flex flex-col items-center gap-3">
            <div className="rounded-xl bg-white p-3">
              <QRCodeSVG id="qr-card" value={s.qr_token} size={180} level="M" />
            </div>
            <p className="text-center text-xs text-muted">Unique, unguessable token. Contains no personal data.</p>
            <p className="text-sm">
              30-day attendance: <span className="font-semibold">{s.attendance_pct ?? "-"}%</span>
            </p>
          </CardBody>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader title="Batches" />
          <CardBody className="space-y-2">
            {s.batches.map((b) => (
              <div key={b.id} className="flex items-center gap-2 text-sm">
                <span className="font-medium">{b.name}</span>
                <StatusBadge status={b.status} />
                {b.status === "active" && (
                  <Button size="sm" variant="ghost" className="ml-auto" onClick={() => run(() => api(`/students/${s.id}/enrollments/${b.id}`, { method: "DELETE" }), "Removed from batch")}>
                    Remove
                  </Button>
                )}
              </div>
            ))}
            <div className="flex gap-2 pt-2">
              <Select value={enroll} onChange={(e) => setEnroll(e.target.value)}>
                <option value="">Enrol in batch…</option>
                {batches.data
                  ?.filter((b) => b.branch?.id === s.branch?.id && b.is_active && !s.batches.some((x) => x.id === b.id && x.status === "active"))
                  .map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name} ({b.start_time}, {b.enrolled ?? 0}/{b.capacity})
                    </option>
                  ))}
              </Select>
              <Button disabled={!enroll} onClick={() => run(async () => { await api(`/students/${s.id}/enrollments`, { body: { batch_id: enroll } }); setEnroll(""); }, "Enrolled")}>
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </CardBody>
        </Card>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Memberships"
            action={
              <Button size="sm" variant="secondary" onClick={() => setMem({ plan_name: "", start_date: todayIST(), end_date: "", fee_amount: "", paid: true })}>
                <Plus className="h-3.5 w-3.5" /> Renew / add
              </Button>
            }
          />
          <Table>
            <thead>
              <tr>
                <Th>Plan</Th>
                <Th>Period</Th>
                <Th className="text-right">Fee</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {s.memberships.map((m) => (
                <tr key={m.id}>
                  <Td>{m.plan_name}</Td>
                  <Td className="text-xs">
                    {fmtDate(m.start_date)} - {fmtDate(m.end_date)}
                  </Td>
                  <Td className="text-right tabular-nums">{inr(m.fee_amount)}</Td>
                  <Td>
                    <StatusBadge status={m.status} />
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
        <Card>
          <CardHeader
            title="Payments"
            action={
              <Select value={payMethod} onChange={(e) => setPayMethod(e.target.value)} className="h-8 w-28 text-xs" aria-label="Payment method for Mark paid">
                {["cash", "upi", "card", "bank"].map((m) => (
                  <option key={m} value={m}>
                    {m.toUpperCase()}
                  </option>
                ))}
              </Select>
            }
          />
          <Table>
            <thead>
              <tr>
                <Th>Amount</Th>
                <Th>Category</Th>
                <Th>Date</Th>
                <Th>Status</Th>
                <Th />
              </tr>
            </thead>
            <tbody>
              {s.payments.map((p) => (
                <tr key={p.id}>
                  <Td className="tabular-nums">{inr(p.amount)}</Td>
                  <Td className="text-xs">{label(p.category)}</Td>
                  <Td className="text-xs">{p.paid_on ? `Paid ${fmtDate(p.paid_on)} (${(p.method || "").toUpperCase()})` : `Due ${fmtDate(p.due_on)}`}</Td>
                  <Td>
                    <StatusBadge status={p.status} />
                  </Td>
                  <Td>
                    {p.status !== "paid" && (
                      <Button size="sm" variant="success" onClick={() => run(() => api(`/payments/${p.id}/mark-paid`, { method: "POST", query: { method: payMethod } }), "Payment recorded")}>
                        Mark paid
                      </Button>
                    )}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      </div>

      <Card>
        <CardHeader title="Attendance history" />
        <Table>
          <thead>
            <tr>
              <Th>Date</Th>
              <Th>Batch</Th>
              <Th>Status</Th>
              <Th>Source</Th>
              <Th>Check-in</Th>
            </tr>
          </thead>
          <tbody>
            {s.attendance.slice(0, 40).map((a) => (
              <tr key={a.id}>
                <Td>{fmtDate(a.session_date)}</Td>
                <Td className="text-muted">{a.batch.name}</Td>
                <Td>
                  <StatusBadge status={a.status} />
                </Td>
                <Td className="text-xs text-muted">{label(a.source)}</Td>
                <Td className="text-xs">{fmtTime(a.check_in_at)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
        {s.attendance.length === 0 && <p className="p-4 text-sm text-muted">No attendance recorded yet.</p>}
      </Card>

      {mem && (
        <Modal
          open
          onClose={() => setMem(null)}
          title="Add membership"
          footer={
            <Button
              disabled={mem.plan_name.length < 2 || !mem.end_date || !mem.fee_amount}
              onClick={() =>
                run(async () => {
                  const m = await api<{ id: string }>(`/students/${s.id}/memberships`, {
                    body: { plan_name: mem.plan_name, start_date: mem.start_date, end_date: mem.end_date, fee_amount: Number(mem.fee_amount) },
                  });
                  if (Number(mem.fee_amount) > 0)
                    await api("/payments", {
                      body: {
                        student_id: s.id,
                        membership_id: m.id,
                        amount: Number(mem.fee_amount),
                        category: "membership_fee",
                        status: mem.paid ? "paid" : "pending",
                        paid_on: mem.paid ? todayIST() : null,
                        due_on: mem.start_date,
                        method: mem.paid ? payMethod : null,
                      },
                    });
                  setMem(null);
                }, "Membership added")
              }
            >
              Save
            </Button>
          }
        >
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Plan" className="sm:col-span-2">
              <Input value={mem.plan_name} onChange={(e) => setMem({ ...mem, plan_name: e.target.value })} />
            </Field>
            <Field label="Start">
              <Input type="date" value={mem.start_date} onChange={(e) => setMem({ ...mem, start_date: e.target.value })} />
            </Field>
            <Field label="End">
              <Input type="date" value={mem.end_date} onChange={(e) => setMem({ ...mem, end_date: e.target.value })} />
            </Field>
            <Field label="Fee (INR)">
              <Input type="number" min={0} value={mem.fee_amount} onChange={(e) => setMem({ ...mem, fee_amount: e.target.value })} />
            </Field>
          </div>
          <label className="mt-3 flex items-center gap-2 text-sm">
            <input type="checkbox" className="accent-primary" checked={mem.paid} onChange={(e) => setMem({ ...mem, paid: e.target.checked })} />
            Fee received now via {payMethod.toUpperCase()} (otherwise recorded as pending)
          </label>
        </Modal>
      )}
    </div>
  );
}
