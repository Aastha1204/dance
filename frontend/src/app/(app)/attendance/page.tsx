"use client";

import { Camera, CameraOff, CheckCircle2, QrCode, RefreshCw, XCircle } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, Field, Input, PageHeader, Select, Skeleton, StatusBadge, Table, Tabs, Td, Th } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { Batch, Page } from "@/lib/types";
import { fmtDate, fmtDateTime, fmtTime, label, todayIST } from "@/lib/utils";

type Roster = { student: { id: string; name: string }; phone: string | null; status: string | null; source: string | null; check_in_at: string | null };
type BatchDetail = Batch & { session_date: string; has_class: boolean; window: { check_in_opens: string; class_ends: string; closes: string; state: string }; roster: Roster[] };
type Correction = { id: string; student: string; batch: string; session_date: string; old_status: string | null; new_status: string; reason: string | null; corrected_by: string | null; at: string };

type BD = { detect: (src: CanvasImageSource) => Promise<{ rawValue: string }[]> };
declare global {
  interface Window {
    BarcodeDetector?: new (opts: { formats: string[] }) => BD;
  }
}

function Scanner({ onToken }: { onToken: (t: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [on, setOn] = useState(false);
  const [supported, setSupported] = useState(true);
  const last = useRef({ v: "", t: 0 });

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    setOn(false);
  }, []);

  useEffect(() => {
    setSupported(typeof window !== "undefined" && !!window.BarcodeDetector && !!navigator.mediaDevices);
    return stop;
  }, [stop]);

  useEffect(() => {
    if (!on || !window.BarcodeDetector) return;
    const det = new window.BarcodeDetector({ formats: ["qr_code"] });
    let alive = true;
    const loop = async () => {
      if (!alive || !video.current) return;
      try {
        const codes = await det.detect(video.current);
        const v = codes[0]?.rawValue;
        if (v && (v !== last.current.v || Date.now() - last.current.t > 4000)) {
          last.current = { v, t: Date.now() };
          onToken(v);
        }
      } catch {
        /* frame not ready */
      }
      setTimeout(loop, 350);
    };
    loop();
    return () => {
      alive = false;
    };
  }, [on, onToken]);

  const start = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      stream.current = s;
      if (video.current) {
        video.current.srcObject = s;
        await video.current.play();
      }
      setOn(true);
    } catch (e) {
      toast.error(`Camera unavailable: ${(e as Error).message}`);
    }
  };

  if (!supported)
    return <p className="text-xs text-muted">Camera QR scanning needs a browser with BarcodeDetector (Chrome/Edge on Android, desktop Chrome). Use a USB QR scanner or paste the code below.</p>;
  return (
    <div className="space-y-2">
      <video ref={video} className={on ? "aspect-video w-full rounded-lg bg-black object-cover" : "hidden"} muted playsInline />
      <Button variant={on ? "secondary" : "default"} onClick={on ? stop : start} className="w-full">
        {on ? <CameraOff className="h-4 w-4" /> : <Camera className="h-4 w-4" />} {on ? "Stop camera" : "Scan with camera"}
      </Button>
    </div>
  );
}

function Inner() {
  const sp = useSearchParams();
  const [tab, setTab] = useState<"checkin" | "roster" | "corrections">(sp.get("batch") ? "roster" : "checkin");
  const [token, setToken] = useState("");
  const [log, setLog] = useState<{ ok: boolean; msg: string; at: string }[]>([]);
  const [batchId, setBatchId] = useState(sp.get("batch") || "");
  const [day, setDay] = useState(todayIST());
  const [reason, setReason] = useState("");
  const batches = useApi<Batch[]>("/batches");
  const roster = useApi<BatchDetail>(batchId ? `/batches/${batchId}` : null, { session_date: day });
  const corrections = useApi<Page<Correction>>(tab === "corrections" ? "/attendance/corrections" : null, { page_size: 50 });
  const inputRef = useRef<HTMLInputElement>(null);

  const checkIn = useCallback(
    async (raw: string) => {
      const t = raw.trim().split(/[/?=]/).pop() || "";
      if (t.length < 6) return;
      try {
        const r = await api<{ message: string; status: string }>("/attendance/check-in", { body: { qr_token: t } });
        setLog((l) => [{ ok: true, msg: r.message, at: new Date().toISOString() }, ...l].slice(0, 30));
        toast.success(r.message);
        roster.reload();
      } catch (e) {
        const msg = (e as Error).message;
        setLog((l) => [{ ok: false, msg, at: new Date().toISOString() }, ...l].slice(0, 30));
        if (e instanceof ApiError && e.status === 409) toast.warning(msg);
        else toast.error(msg);
      }
      setToken("");
      inputRef.current?.focus();
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  const mark = async (studentId: string, status: string, prev: string | null) => {
    if (prev && prev !== status && !reason.trim()) {
      toast.error("Enter a correction reason first - changes to existing records are audited.");
      return;
    }
    try {
      await api("/attendance/mark", { body: { batch_id: batchId, student_id: studentId, session_date: day, status, reason: reason || null } });
      toast.success(prev && prev !== status ? `Corrected ${label(prev)} → ${label(status)}` : `Marked ${label(status)}`);
      roster.reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const markAllPresent = async () => {
    if (!roster.data) return;
    const marks = roster.data.roster.filter((r) => !r.status).map((r) => ({ student_id: r.student.id, status: "present" }));
    if (!marks.length) return toast.info("Everyone already has a status");
    try {
      await api("/attendance/bulk-mark", { body: { batch_id: batchId, session_date: day, marks } });
      toast.success(`Marked ${marks.length} present`);
      roster.reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const reconcile = async () => {
    try {
      const r = await api<{ marked_absent: number; sessions_checked?: number }>("/attendance/reconcile", { method: "POST" });
      toast.success(`Reconciliation done: ${r.marked_absent} marked absent (only sessions whose window has closed).`);
      roster.reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const r = roster.data;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Attendance"
        description="QR check-in, manual marking and corrections. Absences are only recorded after a class's check-in window closes."
        actions={
          <Button variant="secondary" onClick={reconcile}>
            <RefreshCw className="h-4 w-4" /> Run absence reconciliation
          </Button>
        }
      />
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { value: "checkin", label: "QR check-in" },
          { value: "roster", label: "Roster & manual marking" },
          { value: "corrections", label: "Corrections log" },
        ]}
      />

      {tab === "checkin" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Scan student QR" description="The system finds the class currently in session for the student" />
            <CardBody className="space-y-4">
              <Scanner onToken={checkIn} />
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  checkIn(token);
                }}
                className="flex gap-2"
              >
                <div className="relative flex-1">
                  <QrCode className="absolute left-2.5 top-2.5 h-4 w-4 text-muted" />
                  <Input ref={inputRef} autoFocus className="pl-8" placeholder="USB scanner / paste QR code, then Enter" value={token} onChange={(e) => setToken(e.target.value)} />
                </div>
                <Button type="submit" disabled={token.trim().length < 6}>
                  Check in
                </Button>
              </form>
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Recent scans" />
            <CardBody className="max-h-[28rem] space-y-1.5 overflow-y-auto">
              {log.length === 0 && <Empty title="No scans yet this session" />}
              {log.map((l, i) => (
                <div key={i} className="flex items-start gap-2 text-sm">
                  {l.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-fg" /> : <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-danger" />}
                  <span className="flex-1">{l.msg}</span>
                  <span className="text-xs text-muted">{fmtTime(l.at)}</span>
                </div>
              ))}
            </CardBody>
          </Card>
        </div>
      )}

      {tab === "roster" && (
        <Card>
          <CardBody className="flex flex-wrap items-end gap-3 border-b border-border">
            <Field label="Batch" className="w-72">
              <Select value={batchId} onChange={(e) => setBatchId(e.target.value)}>
                <option value="">Select a batch…</option>
                {batches.data?.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} - {b.branch?.name} ({b.start_time})
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Session date" className="w-44">
              <Input type="date" max={todayIST()} value={day} onChange={(e) => setDay(e.target.value)} />
            </Field>
            <Field label="Correction reason (required to change an existing status)" className="min-w-64 flex-1">
              <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Arrived without QR card" />
            </Field>
            {r && (
              <Button variant="secondary" onClick={markAllPresent}>
                Mark unmarked present
              </Button>
            )}
          </CardBody>
          {!batchId ? (
            <Empty title="Choose a batch to see its roster" />
          ) : roster.loading && !r ? (
            <Skeleton className="m-4 h-48" />
          ) : roster.error ? (
            <div className="p-4">
              <ErrorBox error={roster.error} onRetry={roster.reload} />
            </div>
          ) : r ? (
            <>
              <div className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
                <span className="font-medium">{r.name}</span>
                <span className="text-muted">
                  {r.start_time}-{r.end_time} · {r.studio?.name || "-"} · {r.instructor?.name || "-"}
                </span>
                {!r.has_class && <Badge tone="warning">No class scheduled on {fmtDate(r.session_date)}</Badge>}
                <Badge tone={r.window.state === "open" ? "success" : r.window.state === "grace" ? "warning" : "default"}>
                  Window {r.window.state} · closes {fmtDateTime(r.window.closes)}
                </Badge>
              </div>
              <Table>
                <thead>
                  <tr>
                    <Th>Student</Th>
                    <Th>Phone</Th>
                    <Th>Status</Th>
                    <Th>Source</Th>
                    <Th>Check-in</Th>
                    <Th className="text-right">Mark</Th>
                  </tr>
                </thead>
                <tbody>
                  {r.roster.length === 0 && (
                    <tr>
                      <Td colSpan={6} className="text-center text-muted">
                        No students enrolled
                      </Td>
                    </tr>
                  )}
                  {r.roster.map((x) => (
                    <tr key={x.student.id}>
                      <Td className="font-medium">{x.student.name}</Td>
                      <Td className="text-muted">{x.phone || "-"}</Td>
                      <Td>{x.status ? <StatusBadge status={x.status} /> : <span className="text-xs text-muted">Not marked</span>}</Td>
                      <Td className="text-xs text-muted">{x.source ? label(x.source) : "-"}</Td>
                      <Td className="text-xs">{fmtTime(x.check_in_at)}</Td>
                      <Td className="text-right">
                        <div className="inline-flex gap-1">
                          {(["present", "late", "absent"] as const).map((s) => (
                            <Button key={s} size="sm" variant={x.status === s ? (s === "absent" ? "danger" : s === "late" ? "secondary" : "success") : "ghost"} onClick={() => x.status !== s && mark(x.student.id, s, x.status)}>
                              {label(s)}
                            </Button>
                          ))}
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </>
          ) : null}
        </Card>
      )}

      {tab === "corrections" && (
        <Card>
          <ErrorBox error={corrections.error} />
          {corrections.data?.items.length === 0 ? (
            <Empty title="No corrections recorded" />
          ) : (
            <Table>
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>Student</Th>
                  <Th>Batch</Th>
                  <Th>Session</Th>
                  <Th>Change</Th>
                  <Th>Reason</Th>
                  <Th>By</Th>
                </tr>
              </thead>
              <tbody>
                {corrections.data?.items.map((c) => (
                  <tr key={c.id}>
                    <Td className="whitespace-nowrap text-xs">{fmtDateTime(c.at)}</Td>
                    <Td>{c.student}</Td>
                    <Td className="text-muted">{c.batch}</Td>
                    <Td>{fmtDate(c.session_date)}</Td>
                    <Td>
                      <StatusBadge status={c.old_status || "none"} /> → <StatusBadge status={c.new_status} />
                    </Td>
                    <Td className="text-muted">{c.reason || "-"}</Td>
                    <Td>{c.corrected_by}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
        </Card>
      )}
    </div>
  );
}

export default function AttendancePage() {
  return (
    <Suspense>
      <Inner />
    </Suspense>
  );
}
