import { useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Anomalies, Forecast as F } from "../types";
import { Badge, Card, ErrorBox, Hint, Takeaway, FilterBar, fmtCompact, fmtNum, NoDatasets, PageHeader, Spinner, useFilters, useLoad } from "../ui";

export default function Forecast() {
  const { datasets, error, f, setF } = useFilters();
  const [metric, setMetric] = useState("revenue");
  const [periods, setPeriods] = useState(3);
  const { data, error: err, loading, reload } = useLoad<F>(f.dataset ? `/analytics/forecast/?dataset=${f.dataset}&metric=${metric}&periods=${periods}` : null);
  const an = useLoad<Anomalies>(f.dataset ? `/analytics/anomalies/?dataset=${f.dataset}` : null);
  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Forecast" /><NoDatasets /></>);

  const unit = data?.granularity === "day" ? "days" : "months";
  const hist = data ? data.history.labels.map((l, i) => ({ label: l, actual: data.history.values[i] as number | null, forecast: null as number | null, band: null as [number, number] | null })) : [];
  const lastIdx = hist.length - 1;
  const rows = data ? [
    ...hist.map((h, i) => (i === lastIdx ? { ...h, forecast: h.actual } : h)),
    ...data.forecast.map((x) => ({ label: x.period, actual: null, forecast: x.value, band: [x.lower, x.upper] as [number, number] })),
  ].slice(-(24 + periods)) : [];

  return (
    <>
      <PageHeader title="Predictive analytics" sub="Forecasts use only your own history, and are refused when there is too little of it."
        actions={<>
          <FilterBar datasets={datasets} f={f} setF={setF} noRange />
          <div><label className="label" htmlFor="fc-metric">Forecast</label><select id="fc-metric" className="input" value={metric} onChange={(e) => setMetric(e.target.value)}><option value="revenue">Revenue</option><option value="expenses">Expenses</option><option value="orders">Orders</option><option value="quantity">Quantity</option></select></div>
          <div><label className="label" htmlFor="fc-n">Next</label><select id="fc-n" className="input" value={periods} onChange={(e) => setPeriods(Number(e.target.value))}>{[1, 2, 3, 4, 6, 9, 12].map((n) => <option key={n} value={n}>{n} periods</option>)}</select></div>
        </>} />
      <div className="hero-bg rounded-2xl p-5 text-white mb-4 shadow-card">
        <p className="text-xs uppercase tracking-wider text-indigo-100">What is this page?</p>
        <p className="mt-1 text-sm sm:text-base">It looks at how your business did in the past and estimates what is likely to happen next. It is an educated estimate, not a promise: the shaded band shows how far off it could reasonably be.</p>
      </div>
      {loading && <Spinner label="Fitting models" />}
      {err && <ErrorBox message={err} onRetry={reload} />}
      {data && !loading && (
        <div className="space-y-4">
          {(() => { const tot = data.forecast.reduce((a, x) => a + x.value, 0), lo = data.forecast.reduce((a, x) => a + x.lower, 0), hi = data.forecast.reduce((a, x) => a + x.upper, 0); return (
            <Card title="The short answer">
              <p className="text-lg font-semibold text-navy-900">Over the next {data.forecast.length} {unit}, expect about {fmtCompact(tot)} in {data.metric}.</p>
              <p className="text-sm text-ink-soft mt-1">Most likely between {fmtCompact(lo)} and {fmtCompact(hi)}. {data.metrics.mape_pct !== null ? `When tested on past months the method was off by about ${data.metrics.mape_pct}% on average, so treat it as a guide for planning stock and cash.` : ""}</p>
            </Card>); })()}
          <Card title={`${data.metric[0].toUpperCase() + data.metric.slice(1)}: past and expected future`}>
            <Hint>The dark line is what really happened. The dashed line is what we expect next, and the shaded area is the range it will probably stay inside ({Math.round(data.confidence * 100)}% of the time).</Hint>
            <div className="h-80"><ResponsiveContainer>
              <ComposedChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
                <CartesianGrid stroke="#E4E6F7" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#8486A6" }} minTickGap={20} /><YAxis tick={{ fontSize: 11, fill: "#8486A6" }} tickFormatter={fmtCompact} width={52} />
                <Tooltip formatter={(v: any) => (Array.isArray(v) ? `${fmtNum(v[0])} to ${fmtNum(v[1])}` : fmtNum(Number(v)))} /><Legend wrapperStyle={{ fontSize: 12 }} />
                <Area dataKey="band" name="Likely range" stroke="none" fill="#6366F1" fillOpacity={0.15} connectNulls />
                <Line dataKey="actual" name="Actual" stroke="#1C1A4B" strokeWidth={2} dot={false} connectNulls={false} />
                <Line dataKey="forecast" name="Forecast" stroke="#6366F1" strokeWidth={2} strokeDasharray="6 4" dot={{ r: 3 }} connectNulls={false} />
              </ComposedChart>
            </ResponsiveContainer></div>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Forecast values">
              <table className="w-full"><thead><tr><th className="th">Period</th><th className="th text-right">Forecast</th><th className="th text-right">Lower</th><th className="th text-right">Upper</th></tr></thead>
                <tbody>{data.forecast.map((x) => <tr key={x.period}><td className="td">{x.period}</td><td className="td text-right tabular-nums font-medium">{fmtNum(x.value)}</td><td className="td text-right tabular-nums">{fmtNum(x.lower)}</td><td className="td text-right tabular-nums">{fmtNum(x.upper)}</td></tr>)}</tbody></table>
            </Card>
            <Card title="Model performance">
              <p className="text-sm">Chosen model: <b>{data.model.replace(/_/g, " ")}</b></p>
              <p className="text-sm text-ink-soft mt-1">Scored on {data.metrics.backtest_folds} rolling tests ({data.metrics.holdout_points} {unit} the model had not seen): average error <b>{data.metrics.mae !== null ? fmtNum(data.metrics.mae) : "n/a"}</b>{data.metrics.mape_pct !== null && <> ({data.metrics.mape_pct}% of actual)</>}. Trend fit R² {data.metrics.trend_r2}.</p>
              {data.models_compared.length > 0 && <table className="w-full mt-3"><thead><tr><th className="th">Model</th><th className="th text-right">Avg error</th><th className="th text-right">Error %</th></tr></thead><tbody>{data.models_compared.map((m) => <tr key={m.model}><td className="td">{m.model.replace(/_/g, " ")}</td><td className="td text-right tabular-nums">{fmtNum(m.mae)}</td><td className="td text-right tabular-nums">{m.mape_pct ?? "–"}</td></tr>)}</tbody></table>}
            </Card>
          </div>
          <Card title="Unusual days (machine learning)" right={an.data && <Badge tone={an.data.anomalies.length ? "amber" : "green"}>{an.data.anomalies.length} found</Badge>}>
            <Hint>Each day's sales are compared with what is normal for that weekday. Days far outside normal are marked in red. This shows that a day was odd, not why: check for a bulk order, a holiday, a closure or a data-entry mistake.</Hint>
            {an.loading && <Spinner label="Scanning days" />}
            {an.error && <p className="text-sm text-ink-soft">{an.error}</p>}
            {an.data && (() => {
              const pts = an.data.series.labels.map((l, i) => ({ label: l, actual: an.data!.series.values[i], normal: an.data!.series.expected[i] }));
              return (
                <>
                  <div className="h-64"><ResponsiveContainer>
                    <ComposedChart data={pts} margin={{ left: 0, right: 8, top: 8 }}>
                      <CartesianGrid stroke="#E4E6F7" vertical={false} />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#8486A6" }} minTickGap={36} /><YAxis tick={{ fontSize: 11, fill: "#8486A6" }} tickFormatter={fmtCompact} width={52} />
                      <Tooltip formatter={(v: any) => fmtNum(Number(v))} /><Legend wrapperStyle={{ fontSize: 12 }} />
                      <Line dataKey="normal" name="Normal for that weekday" stroke="#A3A5C4" strokeDasharray="4 4" dot={false} />
                      <Line dataKey="actual" name="Actual sales" stroke="#6366F1" strokeWidth={1.8} dot={false} />
                      {an.data.anomalies.map((a) => <ReferenceDot key={a.date} x={a.date} y={a.actual} r={5} fill="#F43F5E" stroke="white" />)}
                    </ComposedChart>
                  </ResponsiveContainer></div>
                  {an.data.anomalies.length === 0 ? <Takeaway tone="good">No unusual days in {an.data.days_checked} days. Sales stayed within their normal pattern.</Takeaway> : (
                    <div className="overflow-x-auto mt-3"><table className="w-full"><thead><tr><th className="th">Date</th><th className="th text-right">Sales that day</th><th className="th text-right">Normal for that weekday</th><th className="th">What happened</th></tr></thead>
                      <tbody>{an.data.anomalies.map((a) => <tr key={a.date}><td className="td">{a.date}</td><td className="td text-right tabular-nums">{fmtNum(a.actual)}</td><td className="td text-right tabular-nums">{fmtNum(a.expected)}</td><td className="td"><Badge tone={a.direction === "high" ? "green" : "red"}>{a.change_pct !== null ? `${a.change_pct > 0 ? "+" : ""}${a.change_pct.toFixed(0)}%` : ""} {a.direction === "high" ? "much higher" : "much lower"}</Badge></td></tr>)}</tbody></table></div>
                  )}
                  <p className="text-xs text-ink-faint mt-3">{an.data.method}</p>
                </>
              );
            })()}
          </Card>
          <Card title="Assumptions and limits">
            <ul className="text-sm text-ink-soft list-disc pl-5 space-y-1">{[...data.assumptions, ...data.limitations].map((t) => <li key={t}>{t}</li>)}</ul>
          </Card>
        </div>
      )}
    </>
  );
}
