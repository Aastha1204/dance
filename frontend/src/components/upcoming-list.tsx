"use client";

import Link from "next/link";
import { Empty, ErrorBox } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { EventItem } from "@/lib/types";
import { EVENT_COLORS } from "@/lib/utils";

const DAY = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
const TIME = new Intl.DateTimeFormat("en-IN", { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" });

/** The next few scheduled items, soonest first. Refreshes when a voice command adds one. */
export function UpcomingList({ limit = 5 }: { limit?: number }) {
  // fixed for the life of the component, rounded to the day so the request stays stable
  const from = new Date(new Date().setHours(0, 0, 0, 0));
  const to = new Date(from.getTime() + 180 * 86400000);
  const { data, error, reload } = useApi<EventItem[]>("/events", { start: from.toISOString(), end: to.toISOString() });
  const now = Date.now();
  const items = (data || [])
    .filter((e) => e.status !== "cancelled" && new Date(e.end_at).getTime() > now)
    .sort((a, b) => a.start_at.localeCompare(b.start_at))
    .slice(0, limit);

  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (data && !items.length) return <Empty title="Nothing scheduled" description="Press the mic button and say the date, time and work." />;
  return (
    <ul className="divide-y divide-border">
      {items.map((e) => (
        <li key={e.id}>
          <Link href={`/events/${e.id}`} className="flex items-center gap-4 px-4 py-3 hover:bg-surface-2">
            <span className="h-9 w-1 rounded-full" style={{ background: EVENT_COLORS[e.category] || "#7c5cc4" }} />
            <span className="w-28 shrink-0 text-sm">
              {DAY.format(new Date(e.start_at))}
              <span className="block text-xs text-muted">{TIME.format(new Date(e.start_at))}</span>
            </span>
            <span className="min-w-0 flex-1 truncate text-sm">{e.title}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
