"use client";

import { CalendarDays, MessageCircle, Mic } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { UpcomingList } from "@/components/upcoming-list";
import { Button, Card, CardBody, CardHeader, Empty, StatusBadge } from "@/components/ui";
import { WhatsAppOutbox, waLink, type Delivery } from "@/components/whatsapp-outbox";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page, Task } from "@/lib/types";

type Demo = { message: string; delivery: Delivery };

function PendingTasks() {
  const { data } = useApi<Page<Task>>("/tasks", { page_size: 100 });
  const open = (data?.items ?? [])
    .filter((t) => t.status !== "approved")
    .sort((a, b) => (a.deadline || "9").localeCompare(b.deadline || "9"));
  return (
    <Card>
      <CardHeader title={`Pending work${data ? ` (${open.length})` : ""}`} action={<Link href="/tasks" className="text-xs text-primary hover:underline">All tasks</Link>} />
      {data && !open.length ? (
        <Empty title="No pending work" />
      ) : (
        <ul className="divide-y divide-border">
          {open.slice(0, 5).map((t) => (
            <li key={t.id} className="flex items-center gap-3 px-4 py-3 text-sm">
              <span className="min-w-0 flex-1 truncate">{t.title}</span>
              <StatusBadge status={t.status} />
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function WhatsAppDemo() {
  const [demo, setDemo] = useState<Demo | null>(null);
  const [busy, setBusy] = useState(false);
  const { me } = useAuth();
  const live = me?.integrations.whatsapp === "live";
  const run = async () => {
    setBusy(true);
    try {
      setDemo(await api<Demo>("/integrations/whatsapp/demo", { method: "POST" }));
      window.dispatchEvent(new Event("df:refresh"));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const link = demo ? waLink(demo.delivery.to, demo.message) : null;
  return (
    <Card>
      <CardHeader title="WhatsApp reminder demo" description="One template is used for every event message" />
      <CardBody className="space-y-3">
        <Button onClick={run} disabled={busy}>
          <MessageCircle className="h-4 w-4" /> Show sample reminder
        </Button>
        {demo && (
          <div className="space-y-2">
            <p className="max-w-sm rounded-2xl rounded-tl-sm border border-border bg-surface-2 px-4 py-3 text-sm">{demo.message}</p>
            <p className="text-xs text-muted">{live ? "Queued for WhatsApp. Delivery status appears in Notifications." : "Simulator: nothing has been sent to any phone."}</p>
            {!live && link && (
              <a href={link} target="_blank" rel="noopener noreferrer" className="inline-block text-sm text-primary underline">
                Open in my WhatsApp and send it myself
              </a>
            )}
            {!live && !link && <p className="text-xs text-muted">Add your phone number in Settings to open it in WhatsApp.</p>}
          </div>
        )}
      </CardBody>
    </Card>
  );
}

/** Home for owners and managers: what is coming, what is pending, and how to add more. */
export function SimpleHome() {
  const { me } = useAuth();
  if (!me) return null;
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Namaste, {me.user.full_name}</h1>
        <p className="mt-2 flex items-start gap-2 text-sm text-muted">
          <Mic className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          Say or type: &quot;28 December 2026, 7 PM, Andheri, show&quot;. It goes into the calendar and you get reminders a day and an hour before.
        </p>
      </div>
      <Card>
        <CardHeader
          title="Coming up"
          action={
            <Link href="/calendar" className="flex items-center gap-1 text-xs text-primary hover:underline">
              <CalendarDays className="h-3.5 w-3.5" /> Open calendar
            </Link>
          }
        />
        <UpcomingList />
      </Card>
      <PendingTasks />
      <WhatsAppOutbox />
      <WhatsAppDemo />
    </div>
  );
}
