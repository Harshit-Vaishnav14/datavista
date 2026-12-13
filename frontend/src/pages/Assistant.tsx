import { FormEvent, useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import type { AssistantMessage, DatasetSummary } from "../types";
import { Badge, ErrorBox, fmtCompact, fmtNum, NoDatasets, PageHeader, Spinner, useLoad } from "../ui";

const STARTERS = ["Give me a summary of my business.", "What are the biggest problems in this business?", "What should I improve to increase revenue?", "Which product sells the most?", "Which month and weekday sell the most?", "Were there any unusual days?", "Which customers are likely to stop buying?", "Forecast revenue for the next 3 months."];

function Answer({ m }: { m: AssistantMessage }) {
  const r = m.response;
  return (
    <div className="card p-4 max-w-full">
      <div className="flex items-center gap-2 mb-2"><Badge tone={m.status === "answered" ? "green" : m.status === "unavailable" ? "amber" : "gray"}>{m.status === "answered" ? "Calculated" : m.status === "unavailable" ? "Not enough data" : "Can't answer"}</Badge></div>
      <p className="text-sm text-ink">{r.answer}</p>
      {r.chart && (
        <div className="h-52 mt-3"><ResponsiveContainer>
          {r.chart.type === "line" ? (
            <ComposedChart data={r.chart.labels.map((l, i) => ({ l, a: r.chart!.values[i], f: r.chart!.forecast?.[i] }))}>
              <CartesianGrid stroke="#E4E6F7" vertical={false} /><XAxis dataKey="l" tick={{ fontSize: 10 }} minTickGap={16} /><YAxis tick={{ fontSize: 10 }} tickFormatter={fmtCompact} width={48} /><Tooltip formatter={(v: any) => fmtNum(Number(v))} />
              <Line dataKey="a" name="Actual" stroke="#1C1A4B" strokeWidth={2} dot={false} /><Line dataKey="f" name="Forecast" stroke="#6366F1" strokeDasharray="5 4" strokeWidth={2} />
            </ComposedChart>
          ) : (
            <BarChart data={r.chart.labels.map((l, i) => ({ l, v: r.chart!.values[i] }))}>
              <CartesianGrid stroke="#E4E6F7" vertical={false} /><XAxis dataKey="l" tick={{ fontSize: 10 }} /><YAxis tick={{ fontSize: 10 }} tickFormatter={fmtCompact} width={48} /><Tooltip formatter={(v: any) => fmtNum(Number(v))} />
              <Bar dataKey="v" name={r.chart.label} fill="#6366F1" radius={[4, 4, 0, 0]} />
            </BarChart>
          )}
        </ResponsiveContainer></div>
      )}
      {r.table && r.table.rows.length > 0 && (
        <div className="overflow-x-auto mt-3"><table className="w-full"><thead><tr>{r.table.columns.map((c) => <th key={c} className="th">{c}</th>)}</tr></thead>
          <tbody>{r.table.rows.slice(0, 25).map((row, i) => <tr key={i}>{row.map((v, j) => <td key={j} className="td whitespace-normal">{typeof v === "number" ? fmtNum(v, 2) : v ?? "–"}</td>)}</tr>)}</tbody></table></div>
      )}
      {m.status === "answered" && (r.explanation || r.recommendations?.length || r.data_used) && (
        <div className="mt-3 grid gap-3 sm:grid-cols-2 text-sm">
          {r.explanation && <div><p className="label">How this was calculated</p><p className="text-ink-soft">{r.explanation}</p></div>}
          {!!r.recommendations?.length && <div><p className="label">Recommendations</p><ul className="list-disc pl-5 text-ink-soft">{r.recommendations.map((x) => <li key={x}>{x}</li>)}</ul></div>}
          {r.data_used && <div><p className="label">Data used</p><p className="text-ink-soft">{r.data_used.dataset}: {fmtNum(r.data_used.rows)} rows, latest date {r.data_used.latest_date}. Mapped columns: {Object.entries(r.data_used.columns).map(([k, v]) => `${k} → ${v}`).join(", ")}.</p></div>}
          {(!!r.limitations?.length || r.confidence) && <div><p className="label">Limitations{r.confidence ? ` · confidence ${r.confidence}` : ""}</p>{!!r.limitations?.length ? <ul className="list-disc pl-5 text-ink-soft">{r.limitations.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="text-ink-soft">Confidence reflects how many rows support the answer.</p>}</div>}
        </div>
      )}
      {r.examples && <ul className="text-sm text-ink-soft list-disc pl-5 mt-2">{r.examples.slice(0, 6).map((e) => <li key={e}>{e}</li>)}</ul>}
      {r.source && <p className="text-xs text-ink-faint mt-3">{r.source}</p>}
    </div>
  );
}

export default function Assistant() {
  const list = useLoad<DatasetSummary[]>("/datasets/");
  const [dataset, setDataset] = useState<string | null>(null);
  const [conv, setConv] = useState<number | null>(null);
  const [log, setLog] = useState<AssistantMessage[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { if (list.data?.length && dataset === null) setDataset(list.data[0].id); }, [list.data, dataset]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth" }); }, [log, busy]);

  const ask = async (text: string) => {
    if (!text.trim() || !dataset || busy) return;
    setBusy(true); setErr(""); setQ("");
    try {
      const r = await api<{ conversation_id: number; message: AssistantMessage }>("/assistant/ask/", { body: { dataset, question: text, conversation_id: conv } });
      setConv(r.conversation_id); setLog((l) => [...l, r.message]);
    } catch (e: any) { setErr(e.message); setQ(text); } finally { setBusy(false); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); ask(q); };

  if (list.loading) return <Spinner />;
  if (list.error) return <ErrorBox message={list.error} onRetry={list.reload} />;
  if (!list.data?.length) return (<><PageHeader title="AI Analyst" /><NoDatasets /></>);

  return (
    <>
      <PageHeader title="AI Analyst" sub="Ask in plain English. Answers are calculated from your data with fixed, validated analyses. Nothing is guessed."
        actions={<div><label className="label" htmlFor="as-ds">Dataset</label><select id="as-ds" className="input" value={dataset ?? ""} onChange={(e) => { setDataset(e.target.value); setConv(null); setLog([]); }}>{list.data.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>} />
      <div className="space-y-3 mb-4">
        {log.length === 0 && (
          <div className="card p-5"><p className="font-medium text-navy-900">Try one of these</p>
            <div className="flex flex-wrap gap-2 mt-3">{STARTERS.map((s) => <button key={s} className="btn-secondary text-left" onClick={() => ask(s)}>{s}</button>)}</div></div>
        )}
        {log.map((m) => (
          <div key={m.id} className="space-y-2">
            <div className="flex justify-end"><p className="bg-navy-900 text-white text-sm rounded-2xl rounded-br-sm px-4 py-2 max-w-[85%]">{m.question}</p></div>
            <Answer m={m} />
          </div>
        ))}
        {busy && <p className="text-sm text-ink-soft p-2" role="status">Calculating from your data…</p>}
        {err && <ErrorBox message={err} />}
        <div ref={end} />
      </div>
      <form onSubmit={submit} className="sticky bottom-0 bg-surface-alt pt-2 pb-1 flex gap-2">
        <label htmlFor="ask-q" className="sr-only">Your question</label>
        <input id="ask-q" className="input" maxLength={500} placeholder="e.g. Which products have declining sales?" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn-primary" disabled={busy || !q.trim()}>Ask</button>
      </form>
    </>
  );
}
