// Thin API client. The token and the selected organization live in localStorage.
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "";

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const store = {
  get: (k: string) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } },
  del: (k: string) => { try { localStorage.removeItem(k); } catch { /* storage unavailable */ } },
};

export const session = {
  token: () => store.get("dv_token"),
  setToken: (t: string) => store.set("dv_token", t),
  org: () => store.get("dv_org"),
  setOrg: (id: number) => store.set("dv_org", String(id)),
  guest: () => store.get("dv_guest"),
  setGuest: (t: string) => store.set("dv_guest", t),
  clearGuest: () => store.del("dv_guest"),
  clear: () => { store.del("dv_token"); store.del("dv_org"); },
};

function headers(extra?: Record<string, string>) {
  const h: Record<string, string> = { ...extra };
  const t = session.token();
  const g = session.guest();
  if (t) {
    h.Authorization = `Token ${t}`;
    const o = session.org();
    if (o) h["X-Org-Id"] = o;
  } else if (g) h.Authorization = `Guest ${g}`;   // guests never send an organization id
  return h;
}

async function parse(res: Response) {
  if (res.status === 204) return null;
  const text = await res.text();
  try { return text ? JSON.parse(text) : null; } catch { return { error: text.slice(0, 200) }; }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData; headers?: Record<string, string> } = {}): Promise<T> {
  const init: RequestInit = { method: opts.method ?? (opts.body || opts.form ? "POST" : "GET"), headers: headers(opts.headers) };
  if (opts.form) init.body = opts.form;
  else if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
    (init.headers as Record<string, string>)["Content-Type"] = "application/json";
  }
  let res: Response;
  try { res = await fetch(`${BASE}/api${path}`, init); }
  catch { throw new ApiError("Cannot reach the server. Check your connection and try again.", 0); }
  const data = await parse(res);
  if (!res.ok) {
    if (res.status === 401 && (session.token() || session.guest())) {
      if (!session.token()) session.clearGuest(); else session.clear();
      window.dispatchEvent(new Event("dv-logout"));
    }
    throw new ApiError((data && (data.error || data.detail)) || `Request failed (${res.status}).`, res.status, data?.code);
  }
  return data as T;
}

export async function download(path: string, fallbackName: string) {
  let res: Response;
  try { res = await fetch(`${BASE}/api${path}`, { headers: headers() }); }
  catch { throw new ApiError("Cannot reach the server.", 0); }
  if (!res.ok) {
    const data = await parse(res);
    throw new ApiError((data && (data.error || data.detail)) || "Download failed.", res.status);
  }
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") || "";
  const name = /filename="([^"]+)"/.exec(cd)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const qs = (o: Record<string, string | number | undefined | null>) =>
  Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");
