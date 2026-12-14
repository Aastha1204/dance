"use client";

import { Bot, Send, ShieldCheck, User, Wrench } from "lucide-react";
import { Fragment, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Card, CardBody, CardHeader, PageHeader, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cn, label } from "@/lib/utils";

type Pending = { id: string; tool: string; args: Record<string, unknown>; status: string };
type Msg = {
  role: "user" | "assistant";
  content: string;
  mode?: string;
  tools?: { tool: string; args: Record<string, unknown>; ok: boolean }[];
  pending?: Pending[];
  interaction_id?: string;
};

const SUGGESTIONS = [
  "Which branch has the most pending tasks?",
  "Which projects are delayed?",
  "Show employees who did not submit updates yesterday.",
  "Which videos are waiting for approval?",
  "What events are scheduled for this week?",
  "Which students have low attendance?",
  "Which memberships expire this month?",
  "Show overdue tasks",
  "Summarise today's operations.",
];

/** Tiny, safe markdown renderer (bold + bullet lists + line breaks). No HTML injection. */
function Md({ text }: { text: string }) {
  const lines = text.split("\n");
  const inline = (s: string) =>
    s.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, i) =>
      part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part.startsWith("_") && part.endsWith("_") && part.length > 2 ? <em key={i} className="text-muted">{part.slice(1, -1)}</em> : <Fragment key={i}>{part}</Fragment>,
    );
  const out: React.ReactNode[] = [];
  let list: React.ReactNode[] = [];
  const flush = () => {
    if (list.length) out.push(<ul key={out.length}>{list}</ul>);
    list = [];
  };
  lines.forEach((l, i) => {
    const m = l.match(/^\s*[-*•]\s+(.*)/);
    if (m) list.push(<li key={i}>{inline(m[1])}</li>);
    else {
      flush();
      if (l.trim()) out.push(<p key={i}>{inline(l)}</p>);
    }
  });
  flush();
  return <div className="prose-ai text-sm leading-relaxed">{out}</div>;
}

export default function AIAssistantPage() {
  const { me } = useAuth();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [msgs, busy]);

  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    const history = msgs.slice(-10).map((m) => ({ role: m.role, content: m.content }));
    setMsgs((m) => [...m, { role: "user", content: question }]);
    setQ("");
    setBusy(true);
    try {
      const r = await api<{ interaction_id: string; answer: string; mode: string; tool_calls: Msg["tools"]; pending_actions: Pending[] }>("/ai/ask", { body: { question, history } });
      setMsgs((m) => [...m, { role: "assistant", content: r.answer, mode: r.mode, tools: r.tool_calls, pending: r.pending_actions, interaction_id: r.interaction_id }]);
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", content: `Sorry - ${(e as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  };

  const confirmAction = async (msgIdx: number, p: Pending) => {
    const m = msgs[msgIdx];
    try {
      const r = await api<Record<string, unknown>>("/ai/confirm", { body: { interaction_id: m.interaction_id, action_id: p.id } });
      toast.success(typeof r.message === "string" ? r.message : "Action executed");
      setMsgs((all) => all.map((x, i) => (i === msgIdx ? { ...x, pending: x.pending?.map((y) => (y.id === p.id ? { ...y, status: "executed" } : y)) } : x)));
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  const mode = me?.integrations.ai;
  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col gap-4">
      <PageHeader
        title="AI Operations Assistant"
        description={
          <>
            Answers come only from permission-checked database queries scoped to your role.{" "}
            {mode === "claude" ? <Badge tone="success">Claude (tool calling)</Badge> : <Badge tone="info">Offline query engine - no LLM key configured</Badge>}
          </>
        }
      />
      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-4">
        <Card className="flex min-h-0 flex-col lg:col-span-3">
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {msgs.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-center text-muted">
                <Bot className="h-10 w-10 text-primary" />
                <p className="text-sm">Ask about branches, tasks, submissions, events, attendance or memberships.</p>
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i} className={cn("flex gap-3", m.role === "user" && "flex-row-reverse")}>
                <div className={cn("flex h-7 w-7 shrink-0 items-center justify-center rounded-full", m.role === "user" ? "bg-surface-2" : "bg-gradient-to-br from-primary to-accent")}>
                  {m.role === "user" ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4 text-white" />}
                </div>
                <div className={cn("max-w-[85%] rounded-xl px-4 py-2.5", m.role === "user" ? "bg-primary/20" : "border border-border bg-surface-2")}>
                  {m.role === "user" ? <p className="text-sm">{m.content}</p> : <Md text={m.content} />}
                  {m.tools && m.tools.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1 border-t border-border pt-2">
                      {m.tools.map((t, j) => (
                        <Badge key={j} tone={t.ok ? "default" : "danger"}>
                          <Wrench className="h-3 w-3" /> {t.tool}
                        </Badge>
                      ))}
                      {m.mode && <Badge tone="info">{m.mode}</Badge>}
                    </div>
                  )}
                  {m.pending?.map((p) => (
                    <div key={p.id} className="mt-2 rounded-lg border border-warning/40 bg-warning/10 p-2 text-xs">
                      <p className="flex items-center gap-1 font-medium text-fg">
                        <ShieldCheck className="h-3.5 w-3.5" /> Confirmation required: {label(p.tool)}
                      </p>
                      <pre className="mt-1 whitespace-pre-wrap text-muted">{JSON.stringify(p.args, null, 2)}</pre>
                      {p.status === "pending_confirmation" ? (
                        <Button size="sm" className="mt-2" onClick={() => confirmAction(i, p)}>
                          Confirm & send
                        </Button>
                      ) : (
                        <Badge tone="success" className="mt-2">
                          {p.status}
                        </Badge>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}
            {busy && <p className="animate-pulse text-sm text-muted">Querying live data…</p>}
            <div ref={end} />
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(q);
            }}
            className="flex gap-2 border-t border-border p-3"
          >
            <Textarea
              rows={1}
              className="min-h-10 resize-none"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  ask(q);
                }
              }}
              placeholder="Ask a question about your operations…"
              maxLength={2000}
            />
            <Button type="submit" disabled={!q.trim() || busy} className="h-10">
              <Send className="h-4 w-4" />
            </Button>
          </form>
        </Card>
        <Card className="hidden lg:block">
          <CardHeader title="Try asking" />
          <CardBody className="space-y-1.5">
            {SUGGESTIONS.map((s) => (
              <button key={s} onClick={() => ask(s)} className="block w-full cursor-pointer rounded-lg border border-border px-3 py-2 text-left text-xs text-muted hover:border-primary hover:text-fg">
                {s}
              </button>
            ))}
            <p className="pt-2 text-[11px] text-muted">Actions such as sending reminders always ask for your confirmation first. Every question is logged.</p>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
