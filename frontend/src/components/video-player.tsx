"use client";

import { Download, FileVideo, Play } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui";
import { api } from "@/lib/api";
import type { Media } from "@/lib/types";

/** Fetches a short-lived signed URL on demand; media buckets are private. */
export function MediaItem({ m }: { m: Media }) {
  const [url, setUrl] = useState<string | null>(m.url ?? null);
  const [loading, setLoading] = useState(false);
  const load = async () => {
    setLoading(true);
    try {
      const r = await api<{ url: string }>(`/media/${m.id}/download-url`);
      setUrl(r.url);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setLoading(false);
    }
  };
  return (
    <div className="rounded-lg border border-border bg-surface-2 p-2">
      <div className="flex items-center gap-2 text-sm">
        <FileVideo className="h-4 w-4 text-primary" />
        <span className="min-w-0 flex-1 truncate">{m.file_name}</span>
        <span className="text-xs text-muted">{(m.size_bytes / 1048576).toFixed(2)} MB</span>
        {m.status !== "uploaded" ? (
          <span className="text-xs text-fg">{m.status}</span>
        ) : !url ? (
          <Button size="sm" variant="secondary" onClick={load} loading={loading}>
            <Play className="h-3.5 w-3.5" /> Preview
          </Button>
        ) : (
          <a href={url} download={m.file_name} className="text-muted hover:text-fg" title="Download">
            <Download className="h-4 w-4" />
          </a>
        )}
      </div>
      {url && m.mime_type.startsWith("video/") && <video src={url} controls className="mt-2 max-h-80 w-full rounded-md bg-black" preload="metadata" />}
    </div>
  );
}
