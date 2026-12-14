"use client";

import { Play } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, ErrorBox, Field, Input, PageHeader, Skeleton, Table, Tabs, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Page } from "@/lib/types";
import { fmtDateTime, ROLE_LABEL } from "@/lib/utils";

type Prefs = { whatsapp_opt_in: boolean; phone: string | null; preferences: { event_type: string; label: string; in_app: boolean; whatsapp: boolean; email: boolean }[] };
type Rule = { key: string; name: string; enabled: boolean; last_run_at: string | null; last_result: Record<string, unknown> | null };
type Audit = { id: string; at: string; actor_id: string | null; action: string; entity_type: string; summary: string | null; ip: string | null };

function VoiceShortcut() {
  const { can } = useAuth();
  const { data, reload } = useApi<{ has_token: boolean }>("/voice/token");
  const [token, setToken] = useState<string | null>(null);
  if (!can("owner", "branch_manager", "department_head")) return null;
  const url = typeof window !== "undefined" ? `${window.location.origin}/api/voice/command` : "/api/voice/command";
  const create = async () => {
    try {
      const r = await api<{ token: string }>("/voice/token", { method: "POST" });
      setToken(r.token);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const revoke = async () => {
    try {
      await api("/voice/token", { method: "DELETE" });
      setToken(null);
      reload();
      toast.success("Phone shortcut revoked");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const copy = (v: string) => navigator.clipboard?.writeText(v).then(() => toast.success("Copied"));
  return (
    <Card className="lg:col-span-2">
      <CardHeader title="Phone voice shortcut" description="Add events by speaking to your phone's own assistant, even when the phone is locked" />
      <CardBody className="space-y-3 text-sm">
        <p className="text-muted">
          A website cannot listen while the phone is locked or the page is closed. Instead your phone&apos;s assistant listens, turns your words into text and sends that text to this website, which adds the event and sends you reminders.
          Say, for example: <i>&quot;16 December 2026, 5 PM, Andheri branch, dance class&quot;</i> or in Hindi.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button onClick={create}>{data?.has_token ? "Create new token (replaces old)" : "Create token"}</Button>
          {data?.has_token && (
            <Button variant="secondary" onClick={revoke}>
              Revoke
            </Button>
          )}
          <Badge tone={data?.has_token ? "success" : "default"}>{data?.has_token ? "token active" : "no token"}</Badge>
        </div>
        {token && (
          <div className="space-y-1 rounded-lg border border-primary/40 bg-primary/10 p-3">
            <p className="text-xs text-fg">Copy this now. It is shown only once and works like a password for adding events, so keep it private.</p>
            <div className="flex items-center gap-2">
              <code className="flex-1 break-all text-xs">{token}</code>
              <Button size="sm" variant="secondary" onClick={() => copy(token)}>
                Copy
              </Button>
            </div>
          </div>
        )}
        <div className="space-y-1 text-xs text-muted">
          <p>
            Request: <code className="text-fg">POST {url}</code> with header <code className="text-fg">X-Voice-Token: &lt;your token&gt;</code> and JSON body <code className="text-fg">{`{"text": "<what you said>", "source": "shortcut"}`}</code>
          </p>
          <p>
            <b className="text-fg">iPhone:</b> Shortcuts app → New Shortcut → <i>Dictate Text</i> → <i>Get Contents of URL</i> (Method POST, the header above, JSON body with <i>text</i> = Dictated Text) → <i>Speak Text</i> of the reply&apos;s <i>message</i>. Name it &quot;Add event&quot; and say &quot;Hey Siri, add event&quot;. Siri can run it from the lock screen, but iOS may ask you to unlock.
          </p>
          <p>
            <b className="text-fg">Android:</b> Install &quot;HTTP Shortcuts&quot; (or Tasker/Automate), create a POST request with the header and JSON body using a voice-input variable, and start it from a Google Assistant routine or the home screen.
          </p>
          <p>The phone must be able to reach this website&apos;s address. A site that only runs on your computer (localhost) cannot be reached from a phone, so deploy it first (see docs/DEPLOYMENT.md).</p>
        </div>
      </CardBody>
    </Card>
  );
}

function Profile() {
  const { me, refresh } = useAuth();
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [phone, setPhone] = useState(me?.user.phone || "");
  const [optIn, setOptIn] = useState(Boolean(me?.user.whatsapp_opt_in));
  const saveOptIn = async (v: boolean) => {
    setOptIn(v);
    try {
      await api(`/employees/${me!.user.id}`, { method: "PATCH", body: { whatsapp_opt_in: v } });
      toast.success(v ? "WhatsApp notifications on" : "WhatsApp notifications off");
      refresh();
    } catch (e) {
      setOptIn(!v);
      toast.error((e as Error).message);
    }
  };
  const enableDesktop = async () => {
    if (typeof Notification === "undefined") return toast.error("This browser does not support notifications");
    const r = await Notification.requestPermission();
    if (r === "granted") {
      new Notification("Piyush Academy", { body: "Browser alerts are on." });
      toast.success("Browser alerts enabled");
    } else toast.error("Permission was not granted");
  };
  const change = async () => {
    if (pw.new_password !== pw.confirm) return toast.error("Passwords do not match");
    try {
      await api("/auth/change-password", { body: { current_password: pw.current_password, new_password: pw.new_password } });
      toast.success("Password changed");
      setPw({ current_password: "", new_password: "", confirm: "" });
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const savePhone = async () => {
    try {
      await api(`/employees/${me!.user.id}`, { method: "PATCH", body: { phone: phone || null } });
      toast.success("Phone updated");
      refresh();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardHeader title="My profile" />
        <CardBody className="space-y-3 text-sm">
          <p>
            <span className="text-muted">Name:</span> {me?.user.full_name}
          </p>
          <p>
            <span className="text-muted">Email:</span> {me?.user.email}
          </p>
          <p>
            <span className="text-muted">Role:</span> {ROLE_LABEL[me?.role || "employee"]}
          </p>
          <p>
            <span className="text-muted">Branches:</span> {me?.branches.map((b) => b.name).join(", ")}
          </p>
          <div className="flex items-end gap-2">
            <Field label="WhatsApp phone" hint="With country code, e.g. +919876543210" className="flex-1">
              <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="+91…" />
            </Field>
            <Button variant="secondary" onClick={savePhone}>
              Save
            </Button>
          </div>
          <label className="flex cursor-pointer items-start gap-2 text-sm">
            <input type="checkbox" className="mt-0.5 h-4 w-4 accent-primary" checked={optIn} onChange={(e) => saveOptIn(e.target.checked)} />
            <span>
              Send me WhatsApp notifications
              <span className="block text-xs text-muted">You can turn this off any time. Messages are only sent to people who opted in.</span>
            </span>
          </label>
          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={enableDesktop}>
              Enable browser alerts
            </Button>
            <span className="text-xs text-muted">Shows a pop-up on this device while Piyush Academy is open.</span>
          </div>
        </CardBody>
      </Card>
      {me?.integrations.auth === "local" ? (
        <Card>
          <CardHeader title="Change password" />
          <CardBody className="space-y-3">
            <Field label="Current password">
              <Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
            </Field>
            <Field label="New password" hint="At least 10 characters">
              <Input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
            </Field>
            <Field label="Confirm new password">
              <Input type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />
            </Field>
            <Button onClick={change} disabled={pw.new_password.length < 10 || !pw.current_password}>
              Update password
            </Button>
          </CardBody>
        </Card>
      ) : (
        <Card>
          <CardHeader title="Password" />
          <CardBody className="text-sm text-muted">Passwords are managed by Supabase Auth. Use the password reset email flow.</CardBody>
        </Card>
      )}
      <VoiceShortcut />
    </div>
  );
}

function NotificationPrefs() {
  const { data, error, loading, reload, setData } = useApi<Prefs>("/notifications/preferences");
  const toggle = async (event_type: string, ch: "in_app" | "whatsapp" | "email", v: boolean) => {
    const row = data!.preferences.find((p) => p.event_type === event_type)!;
    const next = { ...row, [ch]: v };
    setData({ ...data!, preferences: data!.preferences.map((p) => (p.event_type === event_type ? next : p)) });
    try {
      await api("/notifications/preferences", { method: "PUT", body: { event_type, in_app: next.in_app, whatsapp: next.whatsapp, email: next.email } });
    } catch (e) {
      toast.error((e as Error).message);
      reload();
    }
  };
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  if (loading && !data) return <Skeleton className="h-64" />;
  if (!data) return null;
  return (
    <Card>
      <CardHeader
        title="Notification preferences"
        description={
          data.whatsapp_opt_in ? (
            <>WhatsApp opt-in: yes ({data.phone || "no phone on file"})</>
          ) : (
            <span className="text-fg">You have not opted in to WhatsApp - WhatsApp toggles have no effect until an admin records your consent.</span>
          )
        }
      />
      <Table>
        <thead>
          <tr>
            <Th>Event</Th>
            <Th className="text-center">In-app</Th>
            <Th className="text-center">WhatsApp</Th>
            <Th className="text-center">Email</Th>
          </tr>
        </thead>
        <tbody>
          {data.preferences.map((p) => (
            <tr key={p.event_type}>
              <Td>{p.label}</Td>
              {(["in_app", "whatsapp", "email"] as const).map((ch) => (
                <Td key={ch} className="text-center">
                  <input type="checkbox" className="h-4 w-4 accent-primary" checked={p[ch]} onChange={(e) => toggle(p.event_type, ch, e.target.checked)} aria-label={`${p.label} ${ch}`} />
                </Td>
              ))}
            </tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

function Automation() {
  const { can, me } = useAuth();
  const { data, error, reload } = useApi<Rule[]>("/automation/rules");
  const [running, setRunning] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  const toggle = async (r: Rule) => {
    try {
      await api(`/automation/rules/${r.key}`, { method: "PATCH", body: { enabled: !r.enabled } });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  const run = async (r: Rule) => {
    setRunning(r.key);
    try {
      const res = await api<Record<string, unknown>>(`/automation/run/${r.key}`, { method: "POST" });
      toast.success(`${r.name}: ${JSON.stringify(Object.values(res)[0])}`);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setRunning(null);
    }
  };
  const testWa = async () => {
    try {
      const r = await api<{ status: string; simulated: boolean; to: string | null }>("/integrations/whatsapp/test", { body: { message: msg || "Piyush Academy test message" } });
      if (r.simulated) toast.warning(`SIMULATED - logged for ${r.to || "you"} but not delivered (no WhatsApp credentials).`);
      else toast.success(`Queued to ${r.to} (status: ${r.status}). Delivery is confirmed by Meta webhooks.`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  };
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader title="Automation rules" description="Scheduled by Celery beat; can also be run on demand" />
        <ErrorBox error={error} onRetry={reload} />
        <Table>
          <thead>
            <tr>
              <Th>Rule</Th>
              <Th>Status</Th>
              <Th>Last run</Th>
              <Th>Last result</Th>
              <Th />
            </tr>
          </thead>
          <tbody>
            {data?.map((r) => (
              <tr key={r.key}>
                <Td className="font-medium">{r.name}</Td>
                <Td>{r.enabled ? <Badge tone="success">Enabled</Badge> : <Badge>Disabled</Badge>}</Td>
                <Td className="text-xs text-muted">{r.last_run_at ? fmtDateTime(r.last_run_at) : "Never"}</Td>
                <Td className="max-w-xs truncate font-mono text-xs text-muted">{r.last_result ? JSON.stringify(r.last_result) : "-"}</Td>
                <Td className="whitespace-nowrap text-right">
                  {can("owner", "branch_manager") && (
                    <Button size="sm" variant="secondary" onClick={() => run(r)} loading={running === r.key} disabled={!r.enabled}>
                      <Play className="h-3.5 w-3.5" /> Run now
                    </Button>
                  )}
                  {can("owner") && (
                    <Button size="sm" variant="ghost" onClick={() => toggle(r)}>
                      {r.enabled ? "Disable" : "Enable"}
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
      {me?.role === "owner" && (
        <Card>
          <CardHeader title="WhatsApp integration" description={`Mode: ${me.integrations.whatsapp}`} />
          <CardBody className="flex items-end gap-2">
            <Field label="Send a test message to my phone" className="flex-1">
              <Input value={msg} onChange={(e) => setMsg(e.target.value)} placeholder="Piyush Academy test message" />
            </Field>
            <Button variant="secondary" onClick={testWa}>
              Send test
            </Button>
          </CardBody>
        </Card>
      )}
    </div>
  );
}

function AuditLog() {
  const [page, setPage] = useState(1);
  const { data, error } = useApi<Page<Audit>>("/audit-logs", { page, page_size: 50 });
  return (
    <Card>
      <CardHeader title="Audit log" description="Sensitive actions: logins, approvals, corrections, deletions, permission changes" />
      <ErrorBox error={error} />
      <Table>
        <thead>
          <tr>
            <Th>When</Th>
            <Th>Action</Th>
            <Th>Entity</Th>
            <Th>Summary</Th>
            <Th>IP</Th>
          </tr>
        </thead>
        <tbody>
          {data?.items.map((a) => (
            <tr key={a.id}>
              <Td className="whitespace-nowrap text-xs">{fmtDateTime(a.at)}</Td>
              <Td className="font-mono text-xs">{a.action}</Td>
              <Td className="text-xs text-muted">{a.entity_type}</Td>
              <Td className="text-sm">{a.summary || "-"}</Td>
              <Td className="text-xs text-muted">{a.ip || "-"}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
      {data && data.total > 50 && (
        <div className="flex justify-end gap-2 p-3">
          <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <Button size="sm" variant="secondary" disabled={page * 50 >= data.total} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </div>
      )}
    </Card>
  );
}

export default function SettingsPage() {
  const { can } = useAuth();
  const [tab, setTab] = useState<"profile" | "notifications" | "automation" | "audit">("profile");
  const tabs: { value: typeof tab; label: string }[] = [
    { value: "profile", label: "Profile & security" },
    { value: "notifications", label: "Notifications" },
  ];
  if (can("owner", "branch_manager")) tabs.push({ value: "automation", label: "Automation & integrations" });
  tabs.push({ value: "audit", label: "Audit log" });
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      {tab === "profile" && <Profile />}
      {tab === "notifications" && <NotificationPrefs />}
      {tab === "automation" && <Automation />}
      {tab === "audit" && <AuditLog />}
    </div>
  );
}
