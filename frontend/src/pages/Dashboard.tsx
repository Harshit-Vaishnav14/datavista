import { Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, LabelList, Legend, Line, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { Dashboard as D, Row } from "../types";
import { Badge, bucket, Card, CHART_COLORS, exportChartPng, Hint, Takeaway, Empty, ErrorBox, FilterBar, fmtCompact, fmtNum, fmtPct, KpiCard, NoDatasets, PageHeader, severityTone, Spinner, useFilters, useLoad } from "../ui";

const tick = { fontSize: 11, fill: "#8486A6" };
const tip = { formatter: (v: any) => fmtNum(Number(v), 0) };

export function BreakdownTable({ rows, label }: { rows: Row[]; label: string }) {
  return (
    <div className="overflow-x-auto -mx-1">
      <table className="w-full">
        <thead><tr><th className="th">{label}</th><th className="th text-right">Revenue</th><th className="th text-right">Share</th><th className="th text-right">Orders</th><th className="th text-right">Profit</th><th className="th text-right">Change</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <td className="td max-w-[220px] truncate" title={r.name}>{r.name}</td>
              <td className="td text-right tabular-nums">{fmtNum(r.revenue)}</td>
              <td className="td text-right tabular-nums">{r.share_pct.toFixed(1)}%</td>
              <td className="td text-right tabular-nums">{fmtNum(r.orders)}</td>
              <td className="td text-right tabular-nums">{r.profit === null ? "–" : fmtNum(r.profit)}</td>
              <td className={`td text-right tabular-nums ${r.change_pct === null ? "" : r.change_pct >= 0 ? "text-emerald-700" : "text-red-700"}`}>{fmtPct(r.change_pct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const money = (v: number) => fmtCompact(v);

function Glance({ data }: { data: D }) {
  const k = (key: string) => data.kpis.find((x) => x.key === key);
  const rev = k("total_revenue"), prof = k("net_profit"), ord = k("total_orders");
  const dir = (c: number | null) => (c === null ? "" : c >= 0 ? `, up ${c.toFixed(1)}% from the previous period` : `, down ${Math.abs(c).toFixed(1)}% from the previous period`);
  const lines: string[] = [];
  if (rev?.available && rev.value !== null) lines.push(`You made ${money(rev.value)} in sales${dir(rev.change_pct)}.`);
  if (prof?.available && prof.value !== null && rev?.value) lines.push(`After expenses you kept ${money(prof.value)}, which is ${((prof.value / rev.value) * 100).toFixed(0)} out of every 100 you sold.`);
  if (ord?.available && ord.value !== null) lines.push(`That came from ${fmtNum(ord.value)} sales.`);
  const bp = data.top_products?.[0], br = data.regions?.[0];
  if (bp) lines.push(`Your best seller is ${bp.name} (${bp.share_pct.toFixed(0)}% of all sales).`);
  if (br && data.regions!.length > 1) lines.push(`${br.name} is your strongest region.`);
  const bad = data.alerts.length;
  return (
    <div className="hero-bg rounded-2xl p-5 sm:p-6 text-white shadow-card">
      <p className="text-xs uppercase tracking-wider text-indigo-100">Your business at a glance</p>
      <p className="mt-2 text-lg sm:text-xl font-semibold leading-snug">{lines.slice(0, 2).join(" ")}</p>
      <p className="mt-2 text-sm text-indigo-100">{lines.slice(2).join(" ")}</p>
      <p className="mt-3 inline-flex items-center gap-2 text-sm rounded-full bg-white/15 px-3 py-1">{bad ? `${bad} thing${bad > 1 ? "s" : ""} need your attention (see Alerts below)` : "Nothing urgent needs your attention"}</p>
    </div>
  );
}

export default function Dashboard() {
  const { datasets, error, f, setF, query, ready } = useFilters();
  const { data, error: err, loading, reload } = useLoad<D>(ready ? `/analytics/dashboard/?${query}` : null);
  const [weekly, setWeekly] = useState(true);
  const trendBox = useRef<HTMLDivElement>(null);

  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Dashboard" /><NoDatasets /></>);

  const daily = data ? data.series.labels.map((l, i) => ({ label: l, revenue: data.series.revenue[i], previous: data.series.previous_revenue[i], expenses: data.series.expenses?.[i] ?? null, profit: data.series.profit?.[i] ?? null })) : [];
  const useWeeks = weekly && daily.length > 31;
  const series = useWeeks ? bucket(daily, 7, ["revenue", "previous", "expenses", "profit"]) : daily;
  const pnlWeekly = daily.length > 14 && data?.period.granularity !== "month";
  const pnl = pnlWeekly ? bucket(daily, 7, ["revenue", "expenses", "profit"]) : daily;
  const best = daily.length ? daily.reduce((a, b) => (b.revenue > a.revenue ? b : a)) : null;
  const worst = daily.length ? daily.reduce((a, b) => (b.revenue < a.revenue ? b : a)) : null;
  const growth = data?.customer_growth ? data.customer_growth.labels.map((l, i) => ({ label: l, new: data.customer_growth!.new[i], returning: data.customer_growth!.returning[i] })) : [];
  const totExp = data?.series.expenses ? data.series.expenses.reduce((a, b) => a + b, 0) : null;
  const totRev = data ? data.series.revenue.reduce((a, b) => a + b, 0) : 0;
  const unit = data?.period.granularity === "month" ? "month" : "day";

  return (
    <>
      <PageHeader title="Dashboard" sub={data ? `${data.period.label}: ${data.period.start} to ${data.period.end}. ${data.period.previous_start ? `Compared with ${data.period.previous_start} to ${data.period.previous_end}.` : ""}` : undefined}
        actions={<FilterBar datasets={datasets} f={f} setF={setF} />} />
      {!ready && <Empty title="Choose a start and end date" />}
      {loading && <Spinner />}
      {err && <ErrorBox message={err} onRetry={reload} />}
      {data && !loading && (
        <div className="space-y-4 fade-in">
          {data.dataset.is_demo && <p className="text-xs rounded-lg bg-amber-50 text-amber-800 px-3 py-2">This is synthetic sample data, shown only for demonstration. {data.period.note}</p>}
          {data.rows_in_period === 0 && <Empty title="No data in this period">Pick a longer period. The latest date in your data is {data.period.anchor}.</Empty>}
          <Glance data={data} />
          <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">{data.kpis.filter((k) => k.available || k.key !== "conversion_rate").map((k) => <KpiCard key={k.key} k={k} />)}</div>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="Are my sales going up or down?" className="lg:col-span-2" right={<div className="flex gap-2">
              {daily.length > 31 && <button className="btn-secondary !min-h-[30px] !px-2 text-xs" onClick={() => setWeekly((w) => !w)}>{weekly ? "Show daily" : "Show weekly"}</button>}
              <button className="btn-secondary !min-h-[30px] !px-2 text-xs" onClick={() => exportChartPng(trendBox.current, "sales-trend")}>Download image</button></div>}>
              <Hint>Each point is the money from sales in one {useWeeks ? "week" : unit}. The grey dotted line is the same stretch of time just before this one.</Hint>
              <div className="h-72" ref={trendBox}><ResponsiveContainer>
                <ComposedChart data={series} margin={{ left: 0, right: 8, top: 8 }}>
                  <defs><linearGradient id="rv" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6366F1" stopOpacity={0.35} /><stop offset="100%" stopColor="#6366F1" stopOpacity={0} /></linearGradient></defs>
                  <CartesianGrid stroke="#E4E6F7" vertical={false} />
                  <XAxis dataKey="label" tick={tick} minTickGap={28} /><YAxis tick={tick} tickFormatter={fmtCompact} width={52} />
                  <Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
                  <Area type="monotone" dataKey="revenue" name="Sales" stroke="#6366F1" strokeWidth={2.5} fill="url(#rv)" dot={useWeeks ? { r: 3 } : false} />
                  <Line type="monotone" dataKey="previous" name="Previous period" stroke="#A3A5C4" strokeDasharray="5 4" dot={false} />
                </ComposedChart>
              </ResponsiveContainer></div>
              {best && worst && <Takeaway>Your best {unit} was {best.label} ({money(best.revenue)}) and your slowest was {worst.label} ({money(worst.revenue)}).</Takeaway>}
            </Card>
            <Card title="What sells the most?">
              {data.top_products?.length ? (
                <>
                  <Hint>Total sales for each of your best products.</Hint>
                  <div className="h-72"><ResponsiveContainer>
                    <BarChart data={data.top_products.slice(0, 6)} layout="vertical" margin={{ left: 0, right: 48 }}>
                      <XAxis type="number" hide /><YAxis type="category" dataKey="name" tick={tick} width={96} tickFormatter={(v: string) => (v.length > 14 ? v.slice(0, 13) + "…" : v)} axisLine={false} tickLine={false} />
                      <Tooltip {...tip} /><Bar dataKey="revenue" name="Sales" radius={[0, 6, 6, 0]}>
                        {data.top_products.slice(0, 6).map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
                        <LabelList dataKey="revenue" position="right" formatter={(v: any) => fmtCompact(Number(v))} style={{ fontSize: 11, fill: "#525478" }} />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer></div>
                  <Takeaway>{data.top_products[0].name} brings in {data.top_products[0].share_pct.toFixed(0)}% of your sales.</Takeaway>
                </>
              ) : <p className="text-sm text-ink-soft">Map a product column to see this.</p>}
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Am I making money?">
              {data.series.profit ? (
                <>
                  <Hint>Money coming in (sales) against money going out (expenses), {pnlWeekly ? "week by week" : `${unit} by ${unit}`}. The green line is what you keep.</Hint>
                  <div className="h-64"><ResponsiveContainer>
                    <ComposedChart data={pnl} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid stroke="#E4E6F7" vertical={false} />
                      <XAxis dataKey="label" tick={tick} minTickGap={28} /><YAxis tick={tick} tickFormatter={fmtCompact} width={52} />
                      <Tooltip {...tip} /><Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="revenue" name="Sales" fill="#6366F1" radius={[4, 4, 0, 0]} maxBarSize={26} />
                      <Bar dataKey="expenses" name="Expenses" fill="#F43F5E" radius={[4, 4, 0, 0]} maxBarSize={26} />
                      <Line type="monotone" dataKey="profit" name="Profit kept" stroke="#10B981" strokeWidth={2.5} dot={{ r: 3 }} />
                    </ComposedChart>
                  </ResponsiveContainer></div>
                  {totExp !== null && totRev > 0 && <Takeaway tone={totRev - totExp >= 0 ? "good" : "warn"}>Out of every 100 of sales, about {Math.round((totExp / totRev) * 100)} go to expenses and {Math.round(((totRev - totExp) / totRev) * 100)} stay as profit.</Takeaway>}
                </>
              ) : <p className="text-sm text-ink-soft">Map a cost / expense column (Datasets, then Column mapping) to see profit and loss.</p>}
            </Card>
            <Card title="Which area sells the most?">
              {data.regions?.length ? (
                <>
                  <Hint>Share of your sales that comes from each region.</Hint>
                  <div className="h-56 flex flex-col sm:flex-row items-center gap-2">
                    <div className="h-52 w-full sm:w-1/2"><ResponsiveContainer>
                      <PieChart><Pie data={data.regions} dataKey="revenue" nameKey="name" innerRadius="55%" outerRadius="88%" paddingAngle={3} stroke="none">
                        {data.regions.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}
                      </Pie><Tooltip {...tip} /></PieChart>
                    </ResponsiveContainer></div>
                    <ul className="text-sm space-y-1.5 w-full sm:w-1/2">
                      {data.regions.map((r, i) => <li key={r.name} className="flex items-center gap-2"><span className="h-3 w-3 rounded-full shrink-0" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} /><span className="truncate flex-1">{r.name}</span><span className="tabular-nums font-semibold">{r.share_pct.toFixed(0)}%</span></li>)}
                    </ul>
                  </div>
                  {data.regions.length > 1 && <Takeaway>{data.regions[0].name} leads with {data.regions[0].share_pct.toFixed(0)}%. {data.regions[data.regions.length - 1].name} is the smallest at {data.regions[data.regions.length - 1].share_pct.toFixed(0)}%.</Takeaway>}
                </>
              ) : <p className="text-sm text-ink-soft">Map a region column to see this.</p>}
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Are customers coming back?">
              {growth.length ? (
                <>
                  <Hint>Buyers in each {data.customer_growth!.bucket}. "New" bought from you for the first time; "Returning" had bought before.</Hint>
                  <div className="h-60"><ResponsiveContainer>
                    <BarChart data={growth} margin={{ left: 0, right: 8 }}>
                      <CartesianGrid stroke="#E4E6F7" vertical={false} />
                      <XAxis dataKey="label" tick={tick} minTickGap={24} /><YAxis tick={tick} width={36} allowDecimals={false} />
                      <Tooltip /><Legend wrapperStyle={{ fontSize: 12 }} />
                      <Bar dataKey="returning" name="Returning customers" stackId="c" fill="#14B8A6" maxBarSize={34} />
                      <Bar dataKey="new" name="New customers" stackId="c" fill="#F59E0B" radius={[4, 4, 0, 0]} maxBarSize={34} />
                    </BarChart>
                  </ResponsiveContainer></div>
                  {(() => { const n = growth.reduce((a, g) => a + g.new, 0), r = growth.reduce((a, g) => a + g.returning, 0); return n + r > 0 ? <Takeaway>{Math.round((r / (n + r)) * 100)}% of buyer visits came from customers who had bought before. Returning customers are cheaper to keep than new ones are to find.</Takeaway> : null; })()}
                </>
              ) : <p className="text-sm text-ink-soft">Map a customer column to see this.</p>}
            </Card>
            <Card title="Things that need your attention" right={<Link className="text-xs text-brand-600" to="/app/insights">See all</Link>}>
              {data.alerts.length ? (
                <ul className="space-y-3">{data.alerts.map((a) => (
                  <li key={a.id} className="text-sm rounded-lg border border-surface-line p-3"><Badge tone={severityTone(a.severity)}>{a.severity}</Badge> <span className="font-medium">{a.title}</span><p className="text-ink-soft mt-1">{a.description}</p><p className="mt-1 text-brand-700"><b>What to do:</b> {a.suggested_action}</p></li>
                ))}</ul>
              ) : <p className="text-sm text-ink-soft">Good news: nothing needs attention in this period.</p>}
            </Card>
          </div>

          {data.categories && <Card title="Sales by product type"><BreakdownTable rows={data.categories} label="Category" /></Card>}
          {data.top_customers && <Card title="Your best customers"><BreakdownTable rows={data.top_customers} label="Customer" /></Card>}
        </div>
      )}
    </>
  );
}
