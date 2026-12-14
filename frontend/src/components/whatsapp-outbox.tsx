"use client";

import { MessageCircle } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page } from "@/lib/types";
import { timeAgo } from "@/lib/utils";

export type Delivery = { id: string; channel: string; to: string | null; message: string | null; status: string; simulated: boolean; created_at: string; recipient: string | null };

/** wa.me link for a message to a phone number (India +91 assumed when a bare 10-digit number is stored). */
export function waLink(to: string | null, message: string | null): string | null {
  if (!to) return null;
  let digits = to.replace(/\D/g, "");
  if (digits.length === 10) digits = "91" + digits;
  if (digits.length < 11) return null;
  return `https://wa.me/${digits}?text=${encodeURIComponent(message || "")}`;
}

/** Opens the message in the user's own WhatsApp and records the hand-off. Never claims it was delivered. */
export async function sendViaWhatsApp(d: Delivery, after?: () => void) {
  const link = waLink(d.to, d.message);
  if (!link) {
    toast.error("No valid WhatsApp number on file. Add one in Settings.");
    return;
  }
  window.open(link, "_blank", "noopener,noreferrer");
  try {
    await api(`/notifications/deliveries/${d.id}/handoff`, { method: "POST" });
    after?.();
  } catch (e) {
    toast.error((e as Error).message);
  }
}

/**
 * Messages the system wanted to send to *you* on WhatsApp. Without WhatsApp Business API credentials they are only
 * queued (simulator), so each has a button that opens it in your own WhatsApp app to send it yourself.
 */
export function WhatsAppOutbox() {
  const { me } = useAuth();
  const { data, reload } = useApi<Page<Delivery>>(me?.integrations.whatsapp === "live" ? null : "/notifications/deliveries", {
    channel: "whatsapp",
    status: "simulated",
    mine: true,
    page_size: 6,
  });
  const items = data?.items ?? [];
  if (!items.length) return null;
  return (
    <Card className="border-primary/40">
      <CardHeader
        title={
          <span className="flex items-center gap-2">
            <MessageCircle className="h-4 w-4 text-primary" /> WhatsApp outbox <Badge tone="warning">{data!.total} waiting</Badge>
          </span>
        }
        description="WhatsApp Business is not connected, so these were not sent automatically. Tap a message to send it from your own WhatsApp."
      />
      <ul className="divide-y divide-border">
        {items.map((d) => (
          <li key={d.id} className="flex items-start gap-3 px-4 py-2.5">
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 whitespace-pre-line text-sm">{d.message}</p>
              <p className="mt-0.5 text-[11px] text-muted">
                to {d.to || "no number"} · {timeAgo(d.created_at)}
              </p>
            </div>
            <Button size="sm" onClick={() => sendViaWhatsApp(d, () => { reload(); window.dispatchEvent(new Event("df:refresh")); })} disabled={!waLink(d.to, d.message)}>
              <MessageCircle className="h-3.5 w-3.5" /> Send
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
