import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Churn, Segments } from "../types";
import { Badge, Card, CHART_COLORS, ErrorBox, Hint, Takeaway, FilterBar, fmtNum, NoDatasets, PageHeader, Spinner, useFilters, useLoad } from "../ui";

const SEG_HELP: Record<string, string> = {
  Champions: "Your best customers: buy often, recently and spend the most. Reward and protect them.",
  Loyal: "Regular, dependable buyers. Offer a loyalty perk to keep them.",
  Occasional: "Buy now and then. A reminder or offer can bring them back more often.",
  "Low value / lapsed": "Spend little and have not bought for a long time. Try a win-back offer, but do not overspend on them.",
};
const tone = (p: number) => (p >= 0.7 ? "red" : p >= 0.4 ? "amber" : "green");

export default function Customers() {
  const { datasets, error, f, setF } = useFilters();
  const [horizon, setHorizon] = useState(60);
  const seg = useLoad<Segments>(f.dataset ? `/analytics/segments/?dataset=${f.dataset}` : null);
  const churn = useLoad<Churn>(f.dataset ? `/analytics/churn/?dataset=${f.dataset}&horizon=${horizon}` : null);
  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Customers" /><NoDatasets /></>);

  return (
    <>
      <PageHeader title="Customer intelligence (machine learning)" sub="Segments and churn risk are learned from your purchase history, and every model is tested on data it has not seen."
        actions={<><FilterBar datasets={datasets} f={f} setF={setF} noRange /><div><label className="label" htmlFor="ch-h">Churn window</label><select id="ch-h" className="input" value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>{[30, 60, 90, 120].map((n) => <option key={n} value={n}>{n} days</option>)}</select></div></>} />

      <Card title="Which kinds of customers do I have?" className="mb-4">
        <Hint>The system groups customers who behave alike (how recently, how often and how much they buy).</Hint>
        {seg.loading && <Spinner label="Grouping customers" />}
        {seg.error && <ErrorBox message={seg.error} onRetry={seg.reload} />}
        {seg.data && (
          <>
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="h-60"><ResponsiveContainer>
                <BarChart data={seg.data.segments} layout="vertical" margin={{ left: 0, right: 12 }}>
                  <CartesianGrid stroke="#E4E6F7" horizontal={false} />
                  <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: "#8486A6" }} /><YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11, fill: "#525478" }} />
                  <Tooltip formatter={(v: any) => `${v}%`} /><Bar dataKey="revenue_share_pct" name="Share of revenue" radius={[0, 4, 4, 0]}>{seg.data.segments.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}</Bar>
                </BarChart>
              </ResponsiveContainer></div>
              <ul className="space-y-2">{seg.data.segments.map((x, i) => (
                <li key={x.name} className="rounded-lg border border-surface-line p-3 flex gap-3">
                  <span className="h-3 w-3 rounded-full mt-1.5 shrink-0" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} />
                  <div className="min-w-0"><p className="font-semibold text-navy-900 text-sm">{x.name} <span className="font-normal text-ink-soft">· {fmtNum(x.customers)} customers ({x.customer_share_pct}%) · {x.revenue_share_pct}% of sales</span></p>
                    <p className="text-sm text-ink-soft">{SEG_HELP[x.name] ?? "A group of customers who behave alike."} They last bought about {Math.round(x.avg_recency_days)} days ago.</p></div>
                </li>))}</ul>
            </div>
            <p className="text-xs text-ink-faint mt-3">{seg.data.method} Found {seg.data.k} groups (silhouette {seg.data.silhouette}; closer to 1 means clearer groups).</p>
          </>
        )}
      </Card>

      <Card title={`Who might stop buying in the next ${horizon} days?`}>
        <Hint>The system learned from past customers who left. It gives each current customer a "chance of leaving", so you can call or offer something first.</Hint>
        {churn.loading && <Spinner label="Training and testing the model" />}
        {churn.error && <ErrorBox message={churn.error} onRetry={churn.reload} />}
        {churn.data && (() => {
          const c = churn.data, m = c.metrics;
          return (
            <>
              {c.warning && <div className={`rounded-lg p-3 text-sm mb-4 ${c.reliable ? "bg-amber-50 text-amber-800" : "bg-red-50 text-red-800 border border-red-200"}`} role="alert"><b>{c.reliable ? "Note: " : "Do not rely on this model. "}</b>{c.warning}</div>}
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 mb-4">
                {[["High risk", c.bands.high], ["Medium risk", c.bands.medium], ["Low risk", c.bands.low], ["Already inactive", c.already_inactive]].map(([l, v]) => <div key={l as string} className="rounded-lg bg-surface-alt p-3"><p className="text-xs text-ink-soft">{l}</p><p className="text-xl font-semibold tabular-nums">{fmtNum(v as number)}</p></div>)}
                <div className="rounded-lg bg-surface-alt p-3"><p className="text-xs text-ink-soft">Model quality (AUC)</p><p className="text-xl font-semibold tabular-nums">{m.auc}</p><p className="text-[11px] text-ink-faint">0.5 = coin flip, 1 = perfect</p></div>
              </div>
              <p className="text-sm text-ink-soft mb-4">Tested on {fmtNum(m.validation_customers)} customers from a later period than it learned from ({c.model.replace(/_/g, " ")}). Among the riskiest tenth, <b>{m.top_decile_churn_rate_pct}%</b> really left, against <b>{m.base_churn_rate_pct}%</b> of all customers{m.lift ? ` (${m.lift}× better than picking at random)` : ""}. Ranking by days since last purchase alone scores {m.baseline_recency_auc}.</p>
              <div className="grid gap-4 lg:grid-cols-3">
                <div className="lg:col-span-2 overflow-x-auto max-h-96"><table className="w-full"><thead><tr><th className="th">Customer</th><th className="th">Chance of leaving</th><th className="th text-right">Days since last purchase</th><th className="th text-right">Purchases</th><th className="th text-right">Spend</th></tr></thead>
                  <tbody>{c.customers.map((x) => <tr key={x.customer}><td className="td">{x.customer}</td><td className="td"><Badge tone={tone(x.probability)}>{Math.round(x.probability * 100)}%</Badge></td><td className="td text-right tabular-nums">{x.recency_days}</td><td className="td text-right tabular-nums">{x.purchases}</td><td className="td text-right tabular-nums">{fmtNum(x.spend)}</td></tr>)}</tbody></table></div>
                <div><p className="text-sm font-medium mb-2">What the model looks at most</p><ul className="text-sm space-y-2">{c.top_factors.map((t) => <li key={t.feature}><div className="flex justify-between"><span>{t.feature}</span><span className="tabular-nums text-ink-soft">{Math.round(t.importance * 100)}%</span></div><div className="h-1.5 rounded bg-surface-alt mt-1"><div className="h-1.5 rounded bg-brand-500" style={{ width: `${Math.round(t.importance * 100)}%` }} /></div></li>)}</ul></div>
              </div>
              <p className="text-xs text-ink-faint mt-4">{c.method}</p>
              <ul className="text-xs text-ink-faint list-disc pl-5 mt-1">{c.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
            </>
          );
        })()}
      </Card>
    </>
  );
}
