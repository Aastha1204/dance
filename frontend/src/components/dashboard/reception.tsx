"use client";

import { AlertTriangle, GraduationCap, IndianRupee, QrCode, UserPlus } from "lucide-react";
import Link from "next/link";
import { Badge, Button, Card, CardBody, CardHeader, Empty, ErrorBox, PageHeader, Skeleton, Stat, StatusBadge } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { Batch } from "@/lib/types";
import { fmtDate, fmtTime, inr } from "@/lib/utils";

type Roster = { student: { id: string; name: string }; phone: string | null; status: string | null; source: string | null; check_in_at: string | null };
type TodayBatch = Batch & { window: { check_in_opens: string; class_ends: string; closes: string; state: string }; roster: Roster[] };
type RD = {
  today: string;
  attendance_today: { records: number; present: number; late: number; absent: number; attendance_pct: number };
  todays_batches: TodayBatch[];
  expiring_memberships: { days: number; count: number; memberships: { student: string; student_id: string; plan: string; end_date: string; days_left: number; phone: string | null }[] };
  pending_fees: number;
  active_students: number;
};

const WINDOW_TONE: Record<string, "info" | "success" | "warning" | "default"> = { upcoming: "info", open: "success", grace: "warning", closed: "default" };

export function ReceptionDashboard() {
  const { data: d, error, loading, reload } = useApi<RD>("/reception/dashboard");
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !d) return <Skeleton className="h-96" />;
  if (!d) return null;
  const a = d.attendance_today;
  return (
    <div className="space-y-5">
      <PageHeader
        title="Reception desk"
        description={fmtDate(d.today)}
        actions={
          <>
            <Link href="/students?new=1">
              <Button variant="secondary">
                <UserPlus className="h-4 w-4" /> Register student
              </Button>
            </Link>
            <Link href="/attendance">
              <Button>
                <QrCode className="h-4 w-4" /> QR check-in
              </Button>
            </Link>
          </>
        }
      />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Active students" value={d.active_students} icon={<GraduationCap className="h-4 w-4" />} href="/students" />
        <Stat label="Checked in today" value={a.present + a.late} hint={`${a.late} late`} tone="success" />
        <Stat label="Absent today" value={a.absent} hint="Marked only after each class window closes" tone={a.absent ? "danger" : undefined} />
        <Stat label="Pending fees" value={inr(d.pending_fees)} icon={<IndianRupee className="h-4 w-4" />} tone={d.pending_fees ? "warning" : undefined} />
      </div>

      <Card>
        <CardHeader title="Today's classes" description="Check-in opens 30 minutes before class and closes after the grace period" />
        <CardBody className="grid gap-3 lg:grid-cols-2">
          {d.todays_batches.length === 0 && <Empty title="No classes scheduled today" />}
          {d.todays_batches.map((b) => {
            const inCount = b.roster.filter((r) => r.status === "present" || r.status === "late").length;
            return (
              <div key={b.id} className="rounded-lg border border-border bg-surface-2 p-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <p className="text-sm font-medium">{b.name}</p>
                    <p className="text-xs text-muted">
                      {b.start_time}-{b.end_time} · {b.studio?.name || "-"} · {b.instructor?.name || "No instructor"}
                    </p>
                  </div>
                  <Badge tone={WINDOW_TONE[b.window.state]}>Window {b.window.state}</Badge>
                </div>
                <p className="mt-2 text-xs text-muted">
                  {inCount}/{b.roster.length} checked in · closes {fmtTime(b.window.closes)}
                </p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {b.roster.map((r) => (
                    <span key={r.student.id} title={r.check_in_at ? `In at ${fmtTime(r.check_in_at)}` : r.status || "Not yet marked"}>
                      {r.status ? <StatusBadge status={r.status} className="!text-[10px]" /> : <Badge>{r.student.name.split(" ")[0]}</Badge>}
                    </span>
                  ))}
                </div>
                <Link href={`/attendance?batch=${b.id}`} className="mt-2 inline-block text-xs text-primary hover:underline">
                  Open roster →
                </Link>
              </div>
            );
          })}
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={`Memberships expiring in ${d.expiring_memberships.days} days`} description={`${d.expiring_memberships.count} students`} />
        <CardBody className="space-y-1.5">
          {d.expiring_memberships.memberships.length === 0 && <Empty title="No memberships expiring soon" />}
          {d.expiring_memberships.memberships.map((m) => (
            <Link key={m.student_id + m.end_date} href={`/students/${m.student_id}`} className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-surface-2">
              <AlertTriangle className="h-3.5 w-3.5 text-primary" />
              <span className="font-medium">{m.student}</span>
              <span className="text-muted">{m.plan}</span>
              <span className="ml-auto text-xs text-muted">
                ends {fmtDate(m.end_date)} ({m.days_left}d)
              </span>
            </Link>
          ))}
        </CardBody>
      </Card>
    </div>
  );
}
