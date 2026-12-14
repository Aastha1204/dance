"use client";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown, message: string) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

const BRANCH_KEY = "df_branch";

export function getSelectedBranch(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem(BRANCH_KEY) || "";
}

export function setSelectedBranch(id: string) {
  if (id) localStorage.setItem(BRANCH_KEY, id);
  else localStorage.removeItem(BRANCH_KEY);
}

function messageFrom(status: number, body: unknown): string {
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    const d = b.detail;
    if (typeof d === "string") return d;
    if (d && typeof d === "object" && "message" in (d as object)) return String((d as Record<string, unknown>).message);
    if (Array.isArray(b.errors) && b.errors.length) {
      return (b.errors as { field?: string; message?: string }[])
        .map((e) => (e.field ? `${e.field}: ${e.message}` : e.message))
        .join("; ");
    }
  }
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return "You do not have permission to do that.";
  if (status === 404) return "Not found.";
  if (status === 429) return "Too many requests - please slow down.";
  return `Request failed (${status})`;
}

type Opts = { method?: string; body?: unknown; query?: Record<string, unknown>; noBranch?: boolean };

export async function api<T = unknown>(path: string, opts: Opts = {}): Promise<T> {
  let url = path.startsWith("/api") ? path : `/api${path}`;
  if (opts.query) {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(opts.query)) {
      if (v === undefined || v === null || v === "") continue;
      qs.set(k, String(v));
    }
    const s = qs.toString();
    if (s) url += (url.includes("?") ? "&" : "?") + s;
  }
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  const branch = getSelectedBranch();
  if (branch && !opts.noBranch) headers["X-Branch-Id"] = branch;
  const res = await fetch(url, {
    method: opts.method || (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    credentials: "same-origin",
    cache: "no-store",
  });
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("application/json") ? await res.json().catch(() => null) : await res.text();
  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    }
    throw new ApiError(res.status, data && typeof data === "object" ? (data as Record<string, unknown>).detail : data, messageFrom(res.status, data));
  }
  return data as T;
}

/** Direct-to-storage upload with progress, using the signed URL issued by the API. */
export function uploadToSignedUrl(
  url: string,
  file: File,
  headers: Record<string, string>,
  onProgress: (pct: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    for (const [k, v] of Object.entries(headers || {})) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error(`Upload failed (${xhr.status}): ${xhr.responseText.slice(0, 200)}`)));
    xhr.onerror = () => reject(new Error("Network error during upload"));
    xhr.send(file);
  });
}

export async function downloadFile(path: string, filename: string) {
  const headers: Record<string, string> = {};
  const branch = getSelectedBranch();
  if (branch) headers["X-Branch-Id"] = branch;
  const res = await fetch(path, { headers, credentials: "same-origin" });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
