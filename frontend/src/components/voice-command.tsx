"use client";

import { Check, Mic, MicOff, Send, Undo2, Volume2, X } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Badge, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type Result = {
  status: "created" | "needs_info" | "conflict" | "forbidden" | "preview";
  transcript: string;
  message: string;
  message_hi?: string;
  event?: { id: string; title: string };
  draft?: { missing: string[] };
};
type Line = { id: number; heard: string; result?: Result; undone?: boolean; quiet?: boolean };

// The Web Speech API is not in the TypeScript DOM lib.
type Rec = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: { resultIndex: number; results: { isFinal: boolean; 0: { transcript: string } }[] & { length: number } }) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  start: () => void;
  stop: () => void;
};
const getRecognition = (): (new () => Rec) | null => {
  const w = window as unknown as { SpeechRecognition?: new () => Rec; webkitSpeechRecognition?: new () => Rec };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
};

const TONE = { created: "success", needs_info: "warning", conflict: "danger", forbidden: "danger", preview: "info" } as const;

/**
 * Voice / typed commands that add calendar events ("16 December 5 PM Andheri dance class").
 * It listens only while this page is open (browsers do not allow background or locked-screen listening).
 */
export function VoiceCommand() {
  const [open, setOpen] = useState(false);
  const [lang, setLang] = useState<"hi-IN" | "en-IN">("hi-IN");
  const [listening, setListening] = useState(false);
  const [always, setAlways] = useState(true); // demo default: stay in always-listening mode
  const [awake, setAwake] = useState(false);
  const wakeLock = useRef<{ release: () => Promise<void> } | null>(null);
  const [speak, setSpeak] = useState(true);
  const [text, setText] = useState("");
  const [interim, setInterim] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const rec = useRef<Rec | null>(null);
  const wantOn = useRef(false);
  const seq = useRef(0);
  const speakRef = useRef(speak);
  const alwaysRef = useRef(always);
  speakRef.current = speak;
  alwaysRef.current = always;
  const supported = typeof window !== "undefined" && getRecognition() !== null;

  const say = useCallback((msg: string, l: string) => {
    if (!speakRef.current || typeof speechSynthesis === "undefined") return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(msg);
    u.lang = l;
    speechSynthesis.speak(u);
  }, []);

  const submit = useCallback(
    async (heard: string) => {
      const id = ++seq.current;
      setLines((l) => [{ id, heard }, ...l].slice(0, 12));
      try {
        const r = await api<Result>("/voice/command", { body: { text: heard } });
        // while always-listening, ignore ordinary chatter that is clearly not a scheduling command
        const chatter = alwaysRef.current && r.status === "needs_info" && (r.draft?.missing.length ?? 0) >= 2;
        setLines((l) => l.map((x) => (x.id === id ? { ...x, result: r, quiet: chatter } : x)));
        if (chatter) return;
        if (r.status === "created") {
          toast.success(r.message);
          window.dispatchEvent(new Event("df:refresh"));
        } else toast.warning(r.message);
        say(lang === "hi-IN" && r.message_hi ? r.message_hi : r.message, lang);
      } catch (e) {
        toast.error((e as Error).message);
        setLines((l) => l.filter((x) => x.id !== id));
      }
    },
    [lang, say],
  );

  const stop = useCallback(() => {
    wantOn.current = false;
    rec.current?.stop();
    setListening(false);
    setInterim("");
  }, []);

  const start = useCallback(() => {
    const R = getRecognition();
    if (!R) return;
    const r = new R();
    r.lang = lang;
    r.continuous = true;
    r.interimResults = true;
    r.onresult = (e) => {
      let live = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (res.isFinal) {
          const heard = res[0].transcript.trim();
          if (heard.length > 2) submit(heard);
          if (!alwaysRef.current) {
            wantOn.current = false;
            r.stop();
          }
        } else live += res[0].transcript;
      }
      setInterim(live);
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        toast.error("Microphone permission was denied. Allow it in the browser's site settings.");
        wantOn.current = false;
      }
    };
    r.onend = () => {
      if (wantOn.current) {
        try {
          r.start(); // keep listening while the page stays open
          return;
        } catch {
          /* fall through */
        }
      }
      setListening(false);
      setInterim("");
    };
    rec.current = r;
    wantOn.current = true;
    try {
      r.start();
      setListening(true);
    } catch {
      /* already started */
    }
  }, [lang, submit]);

  useEffect(() => () => {
    wantOn.current = false;
    rec.current?.stop();
  }, []);

  // Changing language or the always-listening switch restarts the recogniser cleanly.
  useEffect(() => {
    if (listening) {
      stop();
      setTimeout(start, 300);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang, always]);

  const toggle = () => {
    if (listening) {
      localStorage.setItem("df_voice_auto", "0"); // you turned it off: do not auto-start next time
      stop();
    } else {
      localStorage.setItem("df_voice_auto", "1");
      start();
    }
  };

  // Always-listening demo mode: start by itself when the dashboard opens (unless you switched it off).
  // The browser asks for microphone permission once; after "Allow" it starts without a click.
  useEffect(() => {
    if (!supported || localStorage.getItem("df_voice_auto") === "0") return;
    const t = setTimeout(start, 900);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Keep the screen awake while listening (a locked screen stops the microphone), and resume after tab switches.
  useEffect(() => {
    const nav = navigator as unknown as { wakeLock?: { request: (t: "screen") => Promise<{ release: () => Promise<void> }> } };
    const acquire = async () => {
      if (!nav.wakeLock || wakeLock.current) return;
      try {
        wakeLock.current = await nav.wakeLock.request("screen");
        setAwake(true);
      } catch {
        setAwake(false);
      }
    };
    const release = () => {
      wakeLock.current?.release().catch(() => null);
      wakeLock.current = null;
      setAwake(false);
    };
    if (listening) acquire();
    else release();
    const onVis = () => {
      if (document.visibilityState !== "visible") {
        wakeLock.current = null; // the browser drops the lock when the tab is hidden
        return;
      }
      if (wantOn.current) {
        acquire();
        if (!listening) start();
      }
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listening]);

  const undo = async (line: Line) => {
    if (!line.result?.event) return;
    try {
      await api(`/events/${line.result.event.id}`, { method: "DELETE" });
      setLines((l) => l.map((x) => (x.id === line.id ? { ...x, undone: true } : x)));
      window.dispatchEvent(new Event("df:refresh"));
      toast.success("Event removed");
    } catch (e) {
      toast.error((e as Error).message);
    }
  };

  return (
    <>
      {listening && (
        <button onClick={() => setOpen(true)} className="fixed bottom-8 right-24 z-50 flex cursor-pointer items-center gap-2 rounded-full border border-primary/50 bg-surface/95 px-3 py-1.5 text-xs text-fg backdrop-blur">
          <span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> Listening{awake ? " · screen kept awake" : ""}
        </button>
      )}
      <button
        onClick={() => setOpen((o) => !o)}
        aria-label="Voice command"
        className={cn(
          "btn-3d fixed bottom-5 right-5 z-50 flex h-14 w-14 cursor-pointer items-center justify-center rounded-full border-b-black/25 bg-primary text-white shadow-xl shadow-primary/40",
          listening && "animate-pulse ring-4 ring-primary/40",
        )}
      >
        {listening ? <Mic className="h-6 w-6" /> : <MicOff className="h-6 w-6" />}
      </button>
      {open && (
        <div className="card-3d fixed bottom-24 right-5 z-50 flex max-h-[75vh] w-[min(26rem,calc(100vw-2.5rem))] flex-col rounded-2xl border border-border bg-surface/95 backdrop-blur-md">
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <div>
              <p className="text-sm font-semibold">Voice command</p>
              <p className="text-[11px] text-muted">&quot;16 December 5 PM Andheri dance class&quot; / &quot;16 दिसंबर शाम 5 बजे अंधेरी क्लास&quot;</p>
            </div>
            <button onClick={() => setOpen(false)} aria-label="Close" className="cursor-pointer text-muted hover:text-fg">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="space-y-3 overflow-y-auto p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant={listening ? "danger" : "default"} disabled={!supported} onClick={toggle}>
                <Mic className="h-3.5 w-3.5" /> {listening ? "Stop" : "Start listening"}
              </Button>
              <div className="flex overflow-hidden rounded-lg border border-border text-xs">
                {(["hi-IN", "en-IN"] as const).map((l) => (
                  <button key={l} onClick={() => setLang(l)} className={cn("cursor-pointer px-2.5 py-1.5", lang === l ? "bg-primary text-white" : "text-muted hover:text-fg")}>
                    {l === "hi-IN" ? "हिन्दी" : "English"}
                  </button>
                ))}
              </div>
              <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted">
                <input type="checkbox" className="accent-primary" checked={always} onChange={(e) => setAlways(e.target.checked)} /> Keep listening
              </label>
              <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted">
                <input type="checkbox" className="accent-primary" checked={speak} onChange={(e) => setSpeak(e.target.checked)} />
                <Volume2 className="h-3.5 w-3.5" /> Speak replies
              </label>
            </div>
            {!supported && <p className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2 text-xs text-fg">This browser has no speech recognition (use Chrome or Edge). You can still type the command below.</p>}
            {listening && <p className="text-xs text-primary">Listening{always ? " (stays on while this page is open)" : ""}… {interim && <span className="text-fg">{interim}</span>}</p>}
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (text.trim().length > 2) {
                  submit(text.trim());
                  setText("");
                }
              }}
            >
              <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="…or type it here" maxLength={500} />
              <Button type="submit" size="icon" disabled={text.trim().length < 3} aria-label="Send">
                <Send className="h-4 w-4" />
              </Button>
            </form>
            <ul className="space-y-2">
              {lines
                .filter((l) => !l.quiet)
                .map((l) => (
                  <li key={l.id} className="rounded-lg border border-border bg-surface-2 p-2.5 text-xs">
                    <p className="text-muted">&ldquo;{l.heard}&rdquo;</p>
                    {!l.result ? (
                      <p className="mt-1 animate-pulse">Working…</p>
                    ) : (
                      <div className="mt-1.5 space-y-1.5">
                        <div className="flex items-start gap-2">
                          <Badge tone={TONE[l.result.status]}>{l.undone ? "removed" : l.result.status.replace("_", " ")}</Badge>
                          <span className="flex-1 text-fg">{l.result.message}</span>
                        </div>
                        {l.result.status === "created" && !l.undone && (
                          <div className="flex gap-2">
                            <Link href={`/events/${l.result.event!.id}`} className="flex items-center gap-1 text-primary hover:underline">
                              <Check className="h-3 w-3" /> Open
                            </Link>
                            <button onClick={() => undo(l)} className="flex cursor-pointer items-center gap-1 text-muted hover:text-fg">
                              <Undo2 className="h-3 w-3" /> Undo
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </li>
                ))}
            </ul>
            <p className="text-[11px] leading-relaxed text-muted">
              Listens only while this page is open and the screen is on. For a locked phone, use the{" "}
              <Link href="/settings" className="text-primary underline">
                phone shortcut
              </Link>
              .
            </p>
          </div>
        </div>
      )}
    </>
  );
}
