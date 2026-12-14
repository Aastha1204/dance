import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const TZ = "Asia/Kolkata";

export function fmtDate(v?: string | null) {
  if (!v) return "-";
  const d = v.length === 10 ? new Date(v + "T00:00:00+05:30") : new Date(v);
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric", timeZone: TZ });
}

export function fmtDateTime(v?: string | null) {
  if (!v) return "-";
  return new Date(v).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", timeZone: TZ });
}

export function fmtTime(v?: string | null) {
  if (!v) return "-";
  return new Date(v).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
}

export function timeAgo(v?: string | null) {
  if (!v) return "";
  const s = (Date.now() - new Date(v).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function inr(v?: number | null) {
  if (v === null || v === undefined) return "-";
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(v);
}

export function label(s?: string | null) {
  if (!s) return "-";
  return s.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Local IST "YYYY-MM-DDTHH:mm" for <input type="datetime-local"> -> ISO with +05:30 offset. */
export function localInputToIso(v: string) {
  return v ? `${v}:00+05:30` : null;
}

export function isoToLocalInput(v?: string | null) {
  if (!v) return "";
  const d = new Date(new Date(v).getTime() + 330 * 60000);
  return d.toISOString().slice(0, 16);
}

export function todayIST() {
  return new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10);
}

export const ROLE_LABEL: Record<string, string> = {
  owner: "Owner",
  branch_manager: "Branch Manager",
  department_head: "Department Head",
  employee: "Employee",
  receptionist: "Receptionist",
};

export const TASK_STATUSES = ["not_started", "in_progress", "submitted", "under_review", "approved", "rejected", "overdue"] as const;

export const STATUS_TONE: Record<string, "default" | "success" | "warning" | "danger" | "info" | "primary"> = {
  not_started: "default",
  in_progress: "info",
  submitted: "primary",
  under_review: "warning",
  approved: "success",
  rejected: "danger",
  overdue: "danger",
  active: "success",
  planning: "info",
  on_hold: "warning",
  completed: "success",
  cancelled: "default",
  scheduled: "info",
  confirmed: "primary",
  present: "success",
  late: "warning",
  absent: "danger",
  on_track: "success",
  at_risk: "warning",
  behind: "danger",
  available: "success",
  maintenance: "warning",
  inactive: "default",
  simulated: "warning",
  handed_off: "info",
  sent: "info",
  delivered: "success",
  read: "success",
  failed: "danger",
  queued: "default",
  paid: "success",
  pending: "warning",
  expired: "danger",
  critical: "danger",
  high: "warning",
  medium: "info",
  low: "default",
  warning: "warning",
  info: "info",
  success: "success",
};

export const EVENT_COLORS: Record<string, string> = {
  wedding: "#b4539a",
  wedding_rehearsal: "#8b6fd0",
  dance_shoot: "#3f8f8a",
  movie_choreography: "#5a6fc4",
  dance_class: "#7c5cc4",
  studio_booking: "#7a7691",
  corporate_event: "#4f7fa8",
  live_performance: "#c05a7a",
  custom: "#9a7bd6",
};
