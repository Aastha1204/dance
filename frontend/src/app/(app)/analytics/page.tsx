"use client";

import { Download, FileText } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import { Button, Card, CardBody, CardHeader, ErrorBox, Field, Input, PageHeader, Progress, Select, Skeleton, Stat, Table, Td, Th } from "@/components/ui";
import { downloadFile } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import type { BranchPerf } from "@/lib/types";
import { EVENT_COLORS, inr, label, todayIST } from "@/lib/utils";

type Overview = {
  from: string;
  to: string;
  branch_performance: BranchPerf[];
  employee_productivity: { employee: string; job_title: string | null; assigned_tasks: number; approved_tasks: number; open_tasks: number; overdue_tasks: number; submissions: number; approved_submissions: number; completion_rate: number }[];
  department_performance: { department: string; branch: string; tasks: number; approved: number; open: number; overdue: number; completion_rate: number }[];
  projects: { id: string; title: string; progress: number; status: string; delayed: boolean; branch: string }[];
  attendance: { records: number; present: number; late: number; absent: number; attendance_pct: number; daily: { date: string; present: number; late: number; absent: number }[]; by_branch: { branch: string; attendance_pct: number; records: number }[]; by_batch: { batch: string; branch: string; attendance_pct: number; records: number }[] };
  finance: { income: number; expense: number; net: number; pending_fees: number; monthly: { month: string; income: number; expense: number }[]; by_category: { direction: string; category: string; amount: number }[] };
  memberships: { by_status: Record<string, number>; expiring_14_days: number };
  events: { by_category: Record<string, number>; by_status: Record<string, number>; total_budget: number };
};

const REPORTS = [
  ["branch_performance", "Branch performance"],
  ["employee_productivity", "Employee productivity"],
  ["department_performance", "Department performance"],
  ["project_completion", "Project completion"],
  ["events", "Events"],
  ["attendance", "Attendance by batch"],
  ["attendance_daily", "Attendance by day"],
  ["finance", "Finance (monthly)"],
  ["finance_categories", "Finance by category"],
  ["memberships", "Expiring memberships (60d)"],
  ["pending_work", "Pending work"],
  ["overdue_work", "Overdue work"],
];
const TT = { contentStyle: { background: "#ffffff", border: "1px solid #e2dcf2", borderRadius: 8, fontSize: 12 } };

export default function AnalyticsPage() {
  const monthAgo = new Date(Date.now() - 29 * 86400000 + 330 * 60000).toISOString().slice(0, 10);
  const [start, setStart] = useState(monthAgo);
  const [end, setEnd] = useState(todayIST());
  const [report, setReport] = useState("branch_performance");
  const [exporting, setExporting] = useState<string | null>(null);
  const { data: d, error, loading, reload } = useApi<Overview>("/analytics/overview", { start, end });

  const exp = async (format: "csv" | "pdf") => {
    setExporting(format);
    try {
      await downloadFile(`/api/analytics/export?report=${report}&format=${format}&start=${start}&end=${end}`, `${report}_${start}_${end}.${format}`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setExporting(null);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Analytics & reports" description="All figures are computed from live records for the selected period and your access scope." />
      <Card>
        <CardBody className="flex flex-wrap items-end gap-3">
          <Field label="From" className="w-40">
            <Input type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="To" className="w-40">
            <Input type="date" value={end} min={start} max={todayIST()} onChange={(e) => setEnd(e.target.value)} />
          </Field>
          <div className="ml-auto flex flex-wrap items-end gap-2">
            <Field label="Export report" className="w-60">
              <Select value={report} onChange={(e) => setReport(e.target.value)}>
                {REPORTS.map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </Field>
            <Button variant="secondary" onClick={() => exp("csv")} loading={exporting === "csv"}>
              <Download className="h-4 w-4" /> CSV
            </Button>
            <Button variant="secondary" onClick={() => exp("pdf")} loading={exporting === "pdf"}>
              <FileText className="h-4 w-4" /> PDF
            </Button>
          </div>
        </CardBody>
      </Card>
      <ErrorBox error={error} onRetry={reload} />
      {loading && !d ? (
        <Skeleton className="h-96" />
      ) : d ? (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Stat label="Income" value={inr(d.finance.income)} tone="success" />
            <Stat label="Expenses" value={inr(d.finance.expense)} />
            <Stat label="Net" value={inr(d.finance.net)} tone={d.finance.net < 0 ? "danger" : "success"} />
            <Stat label="Pending fees" value={inr(d.finance.pending_fees)} tone={d.finance.pending_fees ? "warning" : undefined} />
            <Stat label="Attendance" value={`${d.attendance.attendance_pct}%`} hint={`${d.attendance.records} records`} />
            <Stat label="Active memberships" value={d.memberships.by_status.active ?? 0} hint={`${d.memberships.expiring_14_days} expiring in 14d`} />
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card>
              <CardHeader title="Branch comparison" />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.branch_performance}>
                    <CartesianGrid stroke="#e2dcf2" vertical={false} />
                    <XAxis dataKey="branch" stroke="#6b6684" fontSize={11} />
                    <YAxis stroke="#6b6684" fontSize={11} domain={[0, 100]} />
                    <Tooltip {...TT} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="completion_rate" name="Task completion %" fill="#7c5cc4" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="attendance_pct" name="Attendance %" fill="#2d2a3e" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Daily attendance" />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={d.attendance.daily}>
                    <CartesianGrid stroke="#e2dcf2" vertical={false} />
                    <XAxis dataKey="date" stroke="#6b6684" fontSize={10} tickFormatter={(v: string) => v.slice(5)} />
                    <YAxis stroke="#6b6684" fontSize={10} />
                    <Tooltip {...TT} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line dataKey="present" stroke="#b9a7ea" dot={false} strokeWidth={2} />
                    <Line dataKey="late" stroke="#d69a4a" dot={false} strokeWidth={2} />
                    <Line dataKey="absent" stroke="#c2415b" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Income vs expense by month" />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.finance.monthly}>
                    <CartesianGrid stroke="#e2dcf2" vertical={false} />
                    <XAxis dataKey="month" stroke="#6b6684" fontSize={11} />
                    <YAxis stroke="#6b6684" fontSize={10} tickFormatter={(v: number) => `${Math.round(v / 1000)}k`} />
                    <Tooltip {...TT} formatter={(v) => inr(Number(v))} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="income" fill="#b9a7ea" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expense" fill="#c2415b" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Events by category" description={`Total budget ${inr(d.events.total_budget)}`} />
              <CardBody className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={Object.entries(d.events.by_category).map(([k, v]) => ({ name: label(k), key: k, value: v }))} dataKey="value" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}>
                      {Object.keys(d.events.by_category).map((k) => (
                        <Cell key={k} fill={EVENT_COLORS[k] || "#7c5cc4"} stroke="none" />
                      ))}
                    </Pie>
                    <Tooltip {...TT} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </CardBody>
            </Card>
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card>
              <CardHeader title="Employee productivity" description="Assigned vs approved work in the period" />
              <Table className="max-h-96 overflow-y-auto">
                <thead>
                  <tr>
                    <Th>Employee</Th>
                    <Th className="text-right">Assigned</Th>
                    <Th className="text-right">Approved</Th>
                    <Th className="text-right">Overdue</Th>
                    <Th className="text-right">Updates</Th>
                    <Th>Completion</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.employee_productivity.map((e) => (
                    <tr key={e.employee}>
                      <Td>
                        {e.employee} <span className="text-xs text-muted">{e.job_title}</span>
                      </Td>
                      <Td className="text-right tabular-nums">{e.assigned_tasks}</Td>
                      <Td className="text-right tabular-nums">{e.approved_tasks}</Td>
                      <Td className={`text-right tabular-nums ${e.overdue_tasks ? "text-danger" : ""}`}>{e.overdue_tasks}</Td>
                      <Td className="text-right tabular-nums">
                        {e.approved_submissions}/{e.submissions}
                      </Td>
                      <Td className="w-28">
                        <Progress value={e.completion_rate} />
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Card>
            <Card>
              <CardHeader title="Department performance" />
              <Table className="max-h-96 overflow-y-auto">
                <thead>
                  <tr>
                    <Th>Department</Th>
                    <Th>Branch</Th>
                    <Th className="text-right">Tasks</Th>
                    <Th className="text-right">Open</Th>
                    <Th className="text-right">Overdue</Th>
                    <Th>Completion</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.department_performance.map((x) => (
                    <tr key={x.department + x.branch}>
                      <Td>{x.department}</Td>
                      <Td className="text-muted">{x.branch}</Td>
                      <Td className="text-right tabular-nums">{x.tasks}</Td>
                      <Td className="text-right tabular-nums">{x.open}</Td>
                      <Td className={`text-right tabular-nums ${x.overdue ? "text-danger" : ""}`}>{x.overdue}</Td>
                      <Td className="w-28">
                        <div className="flex items-center gap-2">
                          <Progress value={x.completion_rate} />
                          <span className="text-xs tabular-nums">{x.completion_rate}%</span>
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Card>
            <Card>
              <CardHeader title="Attendance by batch" />
              <Table className="max-h-80 overflow-y-auto">
                <thead>
                  <tr>
                    <Th>Batch</Th>
                    <Th>Branch</Th>
                    <Th className="text-right">Records</Th>
                    <Th>Attendance</Th>
                  </tr>
                </thead>
                <tbody>
                  {d.attendance.by_batch.map((b) => (
                    <tr key={b.batch + b.branch}>
                      <Td>{b.batch}</Td>
                      <Td className="text-muted">{b.branch}</Td>
                      <Td className="text-right tabular-nums">{b.records}</Td>
                      <Td className="w-32">
                        <div className="flex items-center gap-2">
                          <Progress value={b.attendance_pct} tone={b.attendance_pct < 70 ? "warning" : "success"} />
                          <span className="text-xs tabular-nums">{b.attendance_pct}%</span>
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Card>
            <Card>
              <CardHeader title="Project completion" />
              <CardBody className="max-h-80 space-y-2 overflow-y-auto">
                {d.projects.map((p) => (
                  <div key={p.id}>
                    <div className="flex justify-between text-sm">
                      <span>
                        {p.title} <span className="text-xs text-muted">· {p.branch}</span>
                      </span>
                      <span className={`text-xs tabular-nums ${p.delayed ? "text-danger" : "text-muted"}`}>
                        {p.progress}% {p.delayed && "delayed"}
                      </span>
                    </div>
                    <Progress value={p.progress} tone={p.delayed ? "danger" : undefined} className="mt-1" />
                  </div>
                ))}
              </CardBody>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
