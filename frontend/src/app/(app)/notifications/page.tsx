"use client";

import { Bell, CheckCheck, MessageCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, Pager, Select, Skeleton, StatusBadge, Table, Tabs, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page } from "@/lib/types";
import { sendViaWhatsApp, waLink } from "@/components/whatsapp-outbox";
import { cn, fmtDateTime, timeAgo } from "@/lib/utils";

type N = { id: string; type: string; title: string; body: string | null; link: string | null; severity: string; is_read: boolean; created_at: string };
type D = { id: string; channel: string; to: string | null; template: string | null; message: string | null; status: string; provider: string | null; attempts: number; last_error: string | null; sent_at: string | null; created_at: string; simulated: boolean; recipient: string | null };

const SEV: Record<string, string> = { critical: "bg-danger", warning: "bg-warning", success: "bg-neutral-300", info: "bg-neutral-400" };

export default function NotificationsPage() {
  const { me } = useAuth();
  const [tab, setTab] = useState<"inbox" | "deliveries">("inbox");
  const [unread, setUnread] = useState(false);
  const [page, setPage] = useState(1);
  const [channel, setChannel] = useState("whatsapp");
  const [dstatus, setDstatus] = useState("");
  const inbox = useApi<Page<N>>(tab === "inbox" ? "/notifications" : null, { unread: unread || undefined, page, page_size: 30 });
  const deliveries = useApi<Page<D>>(tab === "deliveries" ? "/notifications/deliveries" : null, { channel, status: dstatus, page, page_size: 30 });

  const read = async (n: N) => {
    if (n.is_read) return;
    await api(`/notifications/${n.id}/read`, { method: "POST" }).catch(() => null);
    inbox.reload();
    window.dispatchEvent(new Event("df:refresh"));
  };
  const readAll = async () => {
    try {
      await api("/notifications/read-all", { method: "POST" });
      inbox.reload();
      window.dispatchEvent(new Event("df:refresh"));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const waMode = me?.integrations.whatsapp;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Notifications"
        actions={
          tab === "inbox" && (
            <Button variant="secondary" onClick={readAll}>
              <CheckCheck className="h-4 w-4" /> Mark all read
            </Button>
          )
        }
      />
      <div className="flex flex-wrap items-center gap-3">
        <Tabs value={tab} onChange={(v) => { setTab(v); setPage(1); }} tabs={[{ value: "inbox", label: "In-app inbox" }, { value: "deliveries", label: "WhatsApp / email delivery log" }]} />
        {tab === "inbox" && (
          <label className="flex items-center gap-2 text-sm text-muted">
            <input type="checkbox" className="accent-primary" checked={unread} onChange={(e) => { setUnread(e.target.checked); setPage(1); }} /> Unread only
          </label>
        )}
        {tab === "deliveries" && (
          <>
            <Select className="w-36" value={channel} onChange={(e) => { setChannel(e.target.value); setPage(1); }}>
              <option value="whatsapp">WhatsApp</option>
              <option value="email">Email</option>
              <option value="">All channels</option>
            </Select>
            <Select className="w-36" value={dstatus} onChange={(e) => { setDstatus(e.target.value); setPage(1); }}>
              <option value="">Any status</option>
              {["queued", "sent", "delivered", "read", "failed", "simulated"].map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </>
        )}
      </div>

      {tab === "inbox" && (
        <Card>
          <ErrorBox error={inbox.error} onRetry={inbox.reload} />
          {inbox.loading && !inbox.data ? (
            <Skeleton className="m-4 h-64" />
          ) : inbox.data?.items.length === 0 ? (
            <Empty icon={<Bell className="h-6 w-6" />} title="You're all caught up" />
          ) : (
            <div className="divide-y divide-border">
              {inbox.data?.items.map((n) => {
                const inner = (
                  <div className={cn("flex gap-3 px-4 py-3 hover:bg-surface-2", !n.is_read && "bg-primary/5")}>
                    <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.is_read ? "bg-transparent" : SEV[n.severity] || SEV.info)} />
                    <div className="min-w-0 flex-1">
                      <p className={cn("text-sm", !n.is_read && "font-medium")}>{n.title}</p>
                      {n.body && <p className="text-xs text-muted">{n.body}</p>}
                    </div>
                    <span className="shrink-0 text-xs text-muted">{timeAgo(n.created_at)}</span>
                  </div>
                );
                return n.link ? (
                  <Link key={n.id} href={n.link} onClick={() => read(n)} className="block">
                    {inner}
                  </Link>
                ) : (
                  <button key={n.id} onClick={() => read(n)} className="block w-full cursor-pointer text-left">
                    {inner}
                  </button>
                );
              })}
            </div>
          )}
          {inbox.data && inbox.data.total > 30 && <Pager page={page} pageSize={30} total={inbox.data.total} onPage={setPage} />}
        </Card>
      )}

      {tab === "deliveries" && (
        <>
          <div className={cn("flex items-start gap-3 rounded-lg border px-4 py-3 text-sm", waMode === "live" ? "border-success/30 bg-success/10" : "border-warning/30 bg-warning/10 text-fg")}>
            <MessageCircle className="mt-0.5 h-4 w-4 shrink-0" />
            {waMode === "live" ? (
              <span>WhatsApp Cloud API is configured. Statuses update from Meta webhooks (sent → delivered → read).</span>
            ) : (
              <span>
                <b>Simulator mode.</b> WhatsApp credentials are not configured, so messages below were generated and logged but <b>not delivered to any phone</b>. Status
                &quot;simulated&quot; is never reported as delivered.
              </span>
            )}
          </div>
          <Card>
            <ErrorBox error={deliveries.error} onRetry={deliveries.reload} />
            {deliveries.loading && !deliveries.data ? (
              <Skeleton className="m-4 h-64" />
            ) : deliveries.data?.items.length === 0 ? (
              <Empty title="No deliveries logged" />
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>When</Th>
                    <Th>Recipient</Th>
                    <Th>Channel</Th>
                    <Th>Message</Th>
                    <Th>Status</Th>
                    <Th className="text-right">Attempts</Th>
                    <Th />
                  </tr>
                </thead>
                <tbody>
                  {deliveries.data?.items.map((d) => (
                    <tr key={d.id}>
                      <Td className="whitespace-nowrap text-xs">{fmtDateTime(d.created_at)}</Td>
                      <Td>
                        <p className="text-sm">{d.recipient || "-"}</p>
                        <p className="text-xs text-muted">{d.to}</p>
                      </Td>
                      <Td>
                        <Badge>{d.channel}</Badge>
                      </Td>
                      <Td className="max-w-md">
                        <pre className="max-h-24 overflow-y-auto whitespace-pre-wrap font-sans text-xs">{d.message || (d.template ? `Template: ${d.template}` : "-")}</pre>
                        {d.last_error && <p className="text-xs text-danger">{d.last_error}</p>}
                      </Td>
                      <Td>
                        <StatusBadge status={d.status} />
                        {d.simulated && (
                          <p className="mt-0.5 text-[10px] text-fg">{d.status === "handed_off" ? "opened in WhatsApp - delivery not confirmed" : "not delivered"}</p>
                        )}
                      </Td>
                      <Td className="text-right tabular-nums">{d.attempts}</Td>
                      <Td className="text-right">
                        {d.channel === "whatsapp" && d.simulated && waLink(d.to, d.message) && (
                          <Button size="sm" variant="secondary" onClick={() => sendViaWhatsApp(d as never, deliveries.reload)}>
                            <MessageCircle className="h-3.5 w-3.5" /> {d.status === "handed_off" ? "Resend" : "Send"}
                          </Button>
                        )}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
            {deliveries.data && deliveries.data.total > 30 && <Pager page={page} pageSize={30} total={deliveries.data.total} onPage={setPage} />}
          </Card>
        </>
      )}
    </div>
  );
}
