import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, qs } from "./api";
import type { DatasetSummary, Kpi } from "./types";

// ---------- formatting ----------
export function fmtNum(v: number | null | undefined, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  return v.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}
export function fmtCompact(v: number | null | undefined) {
  if (v === null || v === undefined) return "–";
  const a = Math.abs(v);
  if (a >= 1e7) return (v / 1e7).toFixed(2) + " Cr";
  if (a >= 1e5) return (v / 1e5).toFixed(2) + " L";
  if (a >= 1e3) return (v / 1e3).toFixed(1) + "K";
  return fmtNum(v, a < 100 ? 1 : 0);
}
export const fmtPct = (v: number | null | undefined) => (v === null || v === undefined ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`);
export const fmtDate = (s: string) => new Date(s).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

// ---------- small components ----------
export function Spinner({ label = "Loading" }: { label?: string }) {
  // Skeleton placeholders keep the layout steady while data loads.
  return (
    <div className="p-4 sm:p-6 space-y-4 fade-in" role="status" aria-label={`${label}…`}>
      <div className="skeleton h-7 w-48" />
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-24" />)}</div>
      <div className="skeleton h-64" />
      <span className="sr-only">{label}…</span>
    </div>
  );
}
export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 text-red-800 text-sm p-3 flex items-center justify-between gap-3" role="alert">
      <span>{message}</span>
      {onRetry && <button className="btn-secondary !min-h-[32px]" onClick={onRetry}>Retry</button>}
    </div>
  );
}
export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card p-8 text-center">
      <p className="font-semibold text-ink">{title}</p>
      {children && <div className="text-sm text-ink-soft mt-2 max-w-md mx-auto">{children}</div>}
    </div>
  );
}
export function PageHeader({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div className="min-w-0">
        <h1 className="text-xl sm:text-2xl font-semibold text-navy-900">{title}</h1>
        {sub && <p className="text-sm text-ink-soft mt-1">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
export function Card({ title, right, children, className = "" }: { title?: string; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card p-4 min-w-0 ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between gap-2 mb-3">
          {title && <h2 className="text-sm font-semibold text-navy-900">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}
export function Badge({ tone, children }: { tone: "red" | "amber" | "green" | "blue" | "gray"; children: ReactNode }) {
  const cls = { red: "bg-red-50 text-red-700", amber: "bg-amber-50 text-amber-800", green: "bg-emerald-50 text-emerald-700", blue: "bg-brand-50 text-brand-700", gray: "bg-surface-alt text-ink-soft" }[tone];
  return <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${cls}`}>{children}</span>;
}
export const severityTone = (s: string) => ({ critical: "red", warning: "amber", positive: "green", info: "blue" } as const)[s as "critical"] ?? "gray";

const KPI_STYLE: Record<string, { hint: string; tint: string; icon: string }> = {
  total_revenue: { hint: "All money received from sales", tint: "from-indigo-500 to-violet-500", icon: "M12 1v22M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6" },
  net_profit: { hint: "What is left after expenses", tint: "from-emerald-500 to-teal-500", icon: "M3 17l6-6 4 4 8-8M14 7h7v7" },
  total_expenses: { hint: "Money spent to run the business", tint: "from-rose-500 to-pink-500", icon: "M3 7h18v10H3zM3 11h18" },
  total_orders: { hint: "Number of sales made", tint: "from-sky-500 to-cyan-500", icon: "M6 6h15l-1.5 9h-12zM6 6L5 3H2" },
  total_customers: { hint: "Different people who bought", tint: "from-amber-500 to-orange-500", icon: "M16 11a4 4 0 10-8 0 4 4 0 008 0zM4 21a8 8 0 0116 0" },
  growth_rate: { hint: "How fast sales are rising or falling", tint: "from-violet-500 to-fuchsia-500", icon: "M3 17l6-6 4 4 8-8" },
  conversion_rate: { hint: "Visitors who became buyers", tint: "from-slate-400 to-slate-500", icon: "M4 4h16l-6 8v6l-4 2v-8z" },
  avg_order_value: { hint: "Average spend in one sale", tint: "from-teal-500 to-emerald-500", icon: "M4 19V9M10 19V5M16 19v-7M22 19H2" },
};

export function KpiCard({ k }: { k: Kpi }) {
  const val = !k.available ? "Not available" : k.format === "percent" ? fmtPct(k.value) : fmtCompact(k.value);
  const good = k.change_pct !== null && k.change_pct >= 0;
  const st = KPI_STYLE[k.key] ?? KPI_STYLE.total_revenue;
  const full = k.available && k.format !== "percent" && k.value !== null ? new Intl.NumberFormat("en-IN").format(Math.round(k.value)) : undefined;
  return (
    <div className="card p-4 min-w-0 relative overflow-hidden">
      <div className="flex items-start justify-between gap-2">
        <p className="text-xs font-semibold text-ink-soft">{k.label}</p>
        <span className={`h-8 w-8 rounded-lg bg-gradient-to-br ${st.tint} grid place-items-center shrink-0`}><svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d={st.icon} /></svg></span>
      </div>
      <p title={full} className={`mt-1 font-semibold text-navy-900 ${k.available ? "text-2xl" : "text-base text-ink-faint"}`}>{val}</p>
      {k.available && k.change_pct !== null && k.format !== "percent" ? (
        <p className={`text-xs mt-1 font-semibold inline-flex items-center gap-1 rounded-full px-2 py-0.5 ${good ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>{good ? "▲" : "▼"} {fmtPct(k.change_pct)} <span className="font-normal opacity-80">vs previous</span></p>
      ) : (
        <p className="text-xs mt-1 text-ink-faint">{k.reason ?? k.note ?? " "}</p>
      )}
      <p className="text-[11px] mt-2 text-ink-faint">{st.hint}</p>
    </div>
  );
}

// Plain-language helpers used under every chart.
export function Hint({ children }: { children: ReactNode }) {
  return <p className="text-xs text-ink-soft -mt-1 mb-3">{children}</p>;
}
export function Takeaway({ children, tone = "brand" }: { children: ReactNode; tone?: "brand" | "good" | "warn" }) {
  const c = tone === "good" ? "bg-emerald-50 text-emerald-800" : tone === "warn" ? "bg-amber-50 text-amber-800" : "bg-brand-50 text-brand-700";
  return <p className={`mt-3 text-sm rounded-lg px-3 py-2 ${c}`}><b>In simple words: </b>{children}</p>;
}

// Group consecutive rows into buckets (used for weekly views of daily data).
export function bucket<T extends Record<string, any>>(rows: T[], size: number, sumKeys: string[], labelKey = "label"): T[] {
  const out: T[] = [];
  for (let i = 0; i < rows.length; i += size) {
    const chunk = rows.slice(i, i + size);
    const row: Record<string, any> = { [labelKey]: chunk[0][labelKey] };
    for (const k of sumKeys) { const v = chunk.map((r) => r[k]).filter((x) => x !== null && x !== undefined); row[k] = v.length ? v.reduce((a: number, b: number) => a + b, 0) : null; }
    out.push(row as T);
  }
  return out;
}

// ---------- toasts ----------
const ToastCtx = createContext<(msg: string, tone?: "ok" | "err") => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<{ id: number; msg: string; tone: string }[]>([]);
  const push = useCallback((msg: string, tone: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, msg, tone }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 left-4 sm:left-auto z-50 flex flex-col gap-2 items-end pointer-events-none" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`pointer-events-auto rounded-lg px-4 py-3 text-sm shadow-lg max-w-sm ${t.tone === "ok" ? "bg-navy-900 text-white" : "bg-red-700 text-white"}`}>{t.msg}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

// ---------- shared filters ----------
export const RANGES: [string, string][] = [
  ["today", "Latest day"], ["last_7_days", "Last 7 days"], ["last_30_days", "Last 30 days"], ["this_month", "This month"],
  ["last_month", "Last month"], ["this_quarter", "This quarter"], ["last_quarter", "Last quarter"], ["this_year", "This year"], ["last_year", "Last year"], ["all", "All time"], ["custom", "Custom range"],
];

export type Filters = { dataset: string | null; range: string; start: string; end: string };

export function useFilters() {
  const [datasets, setDatasets] = useState<DatasetSummary[] | null>(null);
  const [error, setError] = useState("");
  const [f, setF] = useState<Filters>({ dataset: null, range: "last_30_days", start: "", end: "" });
  useEffect(() => {
    api<DatasetSummary[]>("/datasets/")
      .then((d) => { setDatasets(d); setF((x) => ({ ...x, dataset: x.dataset ?? d[0]?.id ?? null })); })
      .catch((e) => setError(e.message));
  }, []);
  const query = f.dataset ? qs({ dataset: f.dataset, range: f.range, start: f.range === "custom" ? f.start : undefined, end: f.range === "custom" ? f.end : undefined }) : "";
  const ready = !!f.dataset && (f.range !== "custom" || (!!f.start && !!f.end));
  return { datasets, error, f, setF, query, ready };
}

export function FilterBar({ datasets, f, setF, noRange = false }: { datasets: DatasetSummary[]; f: Filters; setF: (u: (x: Filters) => Filters) => void; noRange?: boolean }) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="min-w-[180px]">
        <label className="label" htmlFor="f-ds">Dataset</label>
        <select id="f-ds" className="input" value={f.dataset ?? ""} onChange={(e) => setF((x) => ({ ...x, dataset: e.target.value }))}>
          {datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </div>
      {!noRange && (
        <>
          <div className="min-w-[160px]">
            <label className="label" htmlFor="f-range">Period</label>
            <select id="f-range" className="input" value={f.range} onChange={(e) => setF((x) => ({ ...x, range: e.target.value }))}>
              {RANGES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </div>
          {f.range === "custom" && (
            <>
              <div><label className="label" htmlFor="f-start">From</label><input id="f-start" type="date" className="input" value={f.start} onChange={(e) => setF((x) => ({ ...x, start: e.target.value }))} /></div>
              <div><label className="label" htmlFor="f-end">To</label><input id="f-end" type="date" className="input" value={f.end} onChange={(e) => setF((x) => ({ ...x, end: e.target.value }))} /></div>
            </>
          )}
        </>
      )}
    </div>
  );
}

export function NoDatasets() {
  return (
    <Empty title="No dataset yet">
      Upload a CSV, Excel or JSON file on the <a className="text-brand-600 font-medium" href="/app/datasets">Datasets</a> page, or open the demo workspace if you have one. Everything on this screen is calculated from your own data.
    </Empty>
  );
}

// ---------- data loading hook ----------
export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(!!path);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) { setData(null); setLoading(false); return; }
    let alive = true;
    setLoading(true); setError("");
    api<T>(path).then((d) => alive && setData(d)).catch((e) => alive && (setError(e.message), setData(null))).finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [path, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

export const CHART_COLORS = ["#6366F1", "#14B8A6", "#F59E0B", "#F43F5E", "#0EA5E9", "#A855F7", "#84CC16", "#64748B"];

// ---------- theme ----------
export function useTheme() {
  const [dark, setDark] = useState(() => { try { const t = localStorage.getItem("dv_theme"); return t ? t === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches; } catch { return false; } });
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try { localStorage.setItem("dv_theme", dark ? "dark" : "light"); } catch { /* storage unavailable */ }
  }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}
export function ThemeButton({ className = "" }: { className?: string }) {
  const { dark, toggle } = useTheme();
  return <button className={`btn-secondary !px-3 ${className}`} onClick={toggle} aria-label={dark ? "Switch to light mode" : "Switch to dark mode"} title={dark ? "Light mode" : "Dark mode"}>{dark ? "☀" : "☾"}</button>;
}

// ---------- chart export (PNG of the first SVG chart inside a container) ----------
export function exportChartPng(container: HTMLElement | null, name = "chart") {
  const svg = container?.querySelector("svg.recharts-surface") as SVGSVGElement | null;
  if (!svg) return false;
  const box = svg.getBoundingClientRect();
  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(box.width)); clone.setAttribute("height", String(box.height));
  const dark = document.documentElement.classList.contains("dark");
  const img = new Image();
  img.onload = () => {
    const c = document.createElement("canvas");
    c.width = box.width * 2; c.height = box.height * 2;
    const ctx = c.getContext("2d")!;
    ctx.fillStyle = dark ? "#111B2B" : "#FFFFFF"; ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(img, 0, 0, c.width, c.height);
    c.toBlob((b) => { if (!b) return; const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = `${name}.png`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); });
  };
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(new XMLSerializer().serializeToString(clone));
  return true;
}
