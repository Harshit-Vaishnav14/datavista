import { useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Period, Row } from "../types";
import { Card, Empty, ErrorBox, FilterBar, exportChartPng, fmtCompact, fmtNum, NoDatasets, PageHeader, Spinner, useFilters, useLoad } from "../ui";
import { BreakdownTable } from "./Dashboard";

const TABS: [string, string, string][] = [
  ["product", "Products", "Sales by product"], ["category", "Categories", "Category performance"], ["region", "Regions", "Regional performance"], ["customer", "Customers", "Customer analytics"],
];

export default function Analytics() {
  const { datasets, error, f, setF, query, ready } = useFilters();
  const [dim, setDim] = useState("product");
  const [pick, setPick] = useState<string | null>(null);
  const chartBox = useRef<HTMLDivElement>(null);
  const drill = useLoad<{ value: string; revenue: number; rows: number; monthly: { month: string; revenue: number }[]; splits: Record<string, { name: string; revenue: number }[]> }>(pick && ready ? `/analytics/drilldown/?${query}&dimension=${dim}&value=${encodeURIComponent(pick)}` : null);
  const { data, error: err, loading, reload } = useLoad<{ period: Period; rows: Row[] }>(ready ? `/analytics/breakdown/?${query}&dimension=${dim}` : null);
  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Analytics" /><NoDatasets /></>);
  const title = TABS.find((t) => t[0] === dim)![2];

  return (
    <>
      <PageHeader title="Analytics" sub="Break revenue down by what matters. Only dimensions you have mapped are available." actions={<FilterBar datasets={datasets} f={f} setF={setF} />} />
      <div className="flex gap-2 mb-4 overflow-x-auto" role="tablist">
        {TABS.map(([k, l]) => <button key={k} role="tab" aria-selected={dim === k} className={dim === k ? "btn-primary" : "btn-secondary"} onClick={() => { setDim(k); setPick(null); }}>{l}</button>)}
      </div>
      {loading && <Spinner />}
      {err && <ErrorBox message={err} onRetry={reload} />}
      {data && !loading && (data.rows.length === 0 ? <Empty title="No data in this period" /> : (
        <div className="space-y-4">
          <Card title={`${title} (${data.period.start} to ${data.period.end})`} right={<button className="btn-secondary !min-h-[32px]" onClick={() => exportChartPng(chartBox.current, `${dim}-revenue`)}>Download PNG</button>}>
            <p className="text-xs text-ink-faint mb-2">Click a bar to drill down.</p>
            <div ref={chartBox} style={{ height: Math.max(220, Math.min(data.rows.length, 12) * 34) }}><ResponsiveContainer>
              <BarChart data={data.rows.slice(0, 12)} layout="vertical" margin={{ left: 0, right: 12 }}>
                <CartesianGrid stroke="#E4E6F7" horizontal={false} />
                <XAxis type="number" tickFormatter={fmtCompact} tick={{ fontSize: 11, fill: "#8486A6" }} />
                <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11, fill: "#525478" }} />
                <Tooltip formatter={(v: any) => fmtNum(Number(v))} /><Bar dataKey="revenue" name="Revenue" fill="#6366F1" radius={[0, 4, 4, 0]} cursor="pointer" onClick={(d: any) => setPick(String(d.name))} />
              </BarChart>
            </ResponsiveContainer></div>
          </Card>
          {pick && (
            <Card title={`Drill-down: ${pick}`} right={<button className="btn-secondary !min-h-[32px]" onClick={() => setPick(null)}>Close</button>}>
              {drill.loading && <p className="text-sm text-ink-soft">Loading…</p>}
              {drill.error && <ErrorBox message={drill.error} />}
              {drill.data && (
                <div className="space-y-4">
                  <p className="text-sm">Revenue <b className="tabular-nums">{fmtNum(drill.data.revenue)}</b> across {fmtNum(drill.data.rows)} rows in this period.</p>
                  <div className="h-44"><ResponsiveContainer><BarChart data={drill.data.monthly}><CartesianGrid stroke="#E4E6F7" vertical={false} /><XAxis dataKey="month" tick={{ fontSize: 10 }} /><YAxis tick={{ fontSize: 10 }} tickFormatter={fmtCompact} width={48} /><Tooltip formatter={(v: any) => fmtNum(Number(v))} /><Bar dataKey="revenue" name="Revenue" fill="#14B8A6" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div>
                  <div className="grid gap-3 sm:grid-cols-2">{Object.entries(drill.data.splits).map(([k, rows]) => (
                    <div key={k}><p className="label capitalize">By {k} (top {rows.length})</p><ul className="text-sm">{rows.slice(0, 5).map((r) => <li key={r.name} className="flex justify-between border-t border-surface-line py-1"><span className="truncate">{r.name}</span><span className="tabular-nums">{fmtNum(r.revenue)}</span></li>)}</ul></div>
                  ))}</div>
                </div>
              )}
            </Card>
          )}
          <Card title="Details"><BreakdownTable rows={data.rows} label={TABS.find((t) => t[0] === dim)![1].replace(/s$/, "")} /></Card>
        </div>
      ))}
    </>
  );
}
