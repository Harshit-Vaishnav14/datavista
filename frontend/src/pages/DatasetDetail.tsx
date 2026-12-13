import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { DatasetDetail as DD } from "../types";
import { Badge, Card, ErrorBox, fmtDate, fmtNum, PageHeader, Spinner, useLoad, useToast } from "../ui";

type CleanSummary = { rows_before: number; rows_after: number; cells_trimmed: number; duplicates_removed: number; invalid_rows_removed: number; labels_filled: number; examples: { reason: string; row: Record<string, string> }[] };
const OPTS: [string, string][] = [["trim_text", "Trim extra spaces in text"], ["drop_duplicates", "Remove duplicate rows"], ["drop_invalid_rows", "Remove rows with a missing or invalid date or revenue"], ["fill_missing_labels", "Fill blank product / category / region / customer with “Unknown”"]];

export default function DatasetDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const toast = useToast();
  const ds = useLoad<DD>(`/datasets/${id}/`);
  const preview = useLoad<{ columns: string[]; rows: string[][]; total_rows: number; shown: number; version: number }>(`/datasets/${id}/preview/?limit=25&v=${ds.data?.version ?? ""}`);
  const [mapping, setMapping] = useState<Record<string, string> | null>(null);
  const [opts, setOpts] = useState<Record<string, boolean>>({ trim_text: true, drop_duplicates: true, drop_invalid_rows: true, fill_missing_labels: true });
  const [plan, setPlan] = useState<CleanSummary | null>(null);
  const [busy, setBusy] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (ds.loading && !ds.data) return <Spinner />;
  if (ds.error) return <ErrorBox message={ds.error} onRetry={ds.reload} />;
  const d = ds.data!;
  const map = mapping ?? d.mapping;

  const run = async (label: string, fn: () => Promise<void>) => { setBusy(label); try { await fn(); } catch (e: any) { toast(e.message, "err"); } finally { setBusy(""); } };
  const saveMapping = () => run("map", async () => {
    await api(`/datasets/${id}/mapping/`, { method: "PATCH", body: { mapping: map } });
    setMapping(null); ds.reload(); toast("Column mapping saved.");
  });
  const previewClean = () => run("preview", async () => { const r = await api<{ summary: CleanSummary }>(`/datasets/${id}/clean/`, { body: { options: opts } }); setPlan(r.summary); });
  const applyClean = () => run("apply", async () => { await api(`/datasets/${id}/clean/`, { body: { options: opts, apply: true } }); setPlan(null); ds.reload(); preview.reload(); toast("Cleaned version saved. Your original is still available."); });
  const restore = (n: number) => run("restore", async () => { await api(`/datasets/${id}/versions/${n}/restore/`, { method: "POST", body: {} }); ds.reload(); preview.reload(); toast(`Version ${n} is now in use.`); });
  const remove = () => run("delete", async () => { await api(`/datasets/${id}/`, { method: "DELETE" }); toast("Dataset deleted."); nav("/app/datasets"); });
  const q = d.quality;

  return (
    <>
      <PageHeader title={d.name} sub={`${d.source_filename} · version ${d.version} · ${fmtNum(d.rows)} rows × ${d.columns} columns`}
        actions={can("delete") ? (confirmDelete ? (<><span className="text-sm text-red-700">Delete this dataset and all its versions?</span><button className="btn-danger" onClick={remove} disabled={!!busy}>Yes, delete</button><button className="btn-secondary" onClick={() => setConfirmDelete(false)}>Cancel</button></>) : <button className="btn-danger" onClick={() => setConfirmDelete(true)}>Delete</button>) : undefined} />
      {d.is_demo && <p className="text-xs rounded-lg bg-amber-50 text-amber-800 px-3 py-2 mb-4">Synthetic sample data for demonstration only.</p>}

      {q && (
        <Card title="Data quality" className="mb-4" right={<Badge tone={q.score >= 90 ? "green" : q.score >= 70 ? "amber" : "red"}>Score {q.score}%</Badge>}>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mb-4">
            {[["Rows", q.total_rows], ["Columns", q.total_cols], ["Duplicate rows", q.duplicate_rows], ["Missing values", q.missing_values], ["Invalid records", q.invalid_records]].map(([l, v]) => (
              <div key={l as string} className="rounded-lg bg-surface-alt p-3"><p className="text-xs text-ink-soft">{l}</p><p className="text-lg font-semibold tabular-nums">{fmtNum(v as number)}</p></div>
            ))}
          </div>
          <div className="overflow-x-auto"><table className="w-full"><thead><tr><th className="th">Column</th><th className="th">Detected type</th><th className="th text-right">Missing</th><th className="th text-right">Invalid</th><th className="th text-right">Unique</th></tr></thead>
            <tbody>{q.details.columns.map((c) => <tr key={c.name}><td className="td">{c.name}</td><td className="td"><Badge tone="blue">{c.dtype}</Badge></td><td className="td text-right tabular-nums">{c.missing}</td><td className="td text-right tabular-nums">{c.invalid}</td><td className="td text-right tabular-nums">{c.unique}</td></tr>)}</tbody></table></div>
          <p className="text-xs text-ink-faint mt-3">Score = {q.details.formula}</p>
        </Card>
      )}

      {!!d.suggestions?.length && (
        <Card title="Suggested analyses for this data" className="mb-4">
          <ul className="grid gap-2 sm:grid-cols-2 text-sm">
            {d.suggestions.map((s) => (
              <li key={s.title} className="rounded-lg bg-surface-alt p-3">
                <div className="flex items-center gap-2"><Badge tone={s.available ? "green" : "gray"}>{s.available ? "ready" : "needs mapping"}</Badge><span className="font-medium">{s.title}</span></div>
                <p className="text-ink-soft mt-1">{s.description}{!s.available && ` Map: ${s.missing.join(", ")}.`}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-2 mb-4">
        <Card title="Column mapping" right={can("clean") && <button className="btn-primary !min-h-[34px]" onClick={saveMapping} disabled={!mapping || busy === "map"}>Save mapping</button>}>
          <p className="text-sm text-ink-soft mb-3">Tell DataVista what each column means. Metrics that need an unmapped column are shown as unavailable, never guessed.</p>
          <div className="grid sm:grid-cols-2 gap-3">
            {d.roles.map((r) => (
              <div key={r.key}><label className="label" htmlFor={`map-${r.key}`}>{r.label}</label>
                <select id={`map-${r.key}`} className="input" disabled={!can("clean")} value={map[r.key] ?? ""} onChange={(e) => setMapping({ ...map, [r.key]: e.target.value })}>
                  <option value="">Not mapped</option>
                  {d.columns.filter((c) => r.type === "text" || c.dtype === r.type || r.key === "order_id").map((c) => <option key={c.name}>{c.name}</option>)}
                </select></div>
            ))}
          </div>
        </Card>

        <Card title="Clean data">
          {can("clean") ? (
            <>
              <p className="text-sm text-ink-soft mb-3">Preview exactly what would change. Applying saves a new version; the original is never overwritten.</p>
              <div className="space-y-2">{OPTS.map(([k, l]) => <label key={k} className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-0.5 h-4 w-4" checked={opts[k]} onChange={(e) => { setOpts({ ...opts, [k]: e.target.checked }); setPlan(null); }} />{l}</label>)}</div>
              <div className="flex gap-2 mt-4"><button className="btn-secondary" onClick={previewClean} disabled={!!busy}>{busy === "preview" ? "Checking…" : "Preview changes"}</button></div>
              {plan && (
                <div className="mt-4 rounded-lg border border-brand-100 bg-brand-50 p-3 text-sm">
                  <p className="font-medium">{fmtNum(plan.rows_before)} rows → {fmtNum(plan.rows_after)} rows</p>
                  <ul className="mt-1 text-ink-soft list-disc pl-5"><li>{plan.duplicates_removed} duplicate rows removed</li><li>{plan.invalid_rows_removed} rows with missing or invalid date/revenue removed</li><li>{plan.cells_trimmed} text cells tidied</li><li>{plan.labels_filled} blank labels set to “Unknown”</li></ul>
                  {plan.examples.length > 0 && <details className="mt-2"><summary className="cursor-pointer text-brand-700">Examples of removed rows</summary>{plan.examples.map((x, i) => <p key={i} className="text-xs mt-1 break-words"><b>{x.reason}:</b> {Object.values(x.row).join(" | ")}</p>)}</details>}
                  <button className="btn-primary mt-3" onClick={applyClean} disabled={!!busy}>{busy === "apply" ? "Applying…" : "Apply and save as new version"}</button>
                </div>
              )}
            </>
          ) : <p className="text-sm text-ink-soft">Your role cannot change data.</p>}
        </Card>
      </div>

      <Card title="Version history" className="mb-4">
        <div className="overflow-x-auto"><table className="w-full"><thead><tr><th className="th">Version</th><th className="th">Type</th><th className="th text-right">Rows</th><th className="th">Note</th><th className="th">Created</th><th className="th" /></tr></thead>
          <tbody>{d.versions.map((v) => (
            <tr key={v.number}><td className="td">v{v.number}</td><td className="td"><Badge tone={v.kind === "original" ? "gray" : "blue"}>{v.kind}</Badge></td><td className="td text-right tabular-nums">{fmtNum(v.rows)}</td><td className="td">{v.note}</td><td className="td">{fmtDate(v.created_at)}</td>
              <td className="td text-right">{v.is_current ? <Badge tone="green">in use</Badge> : can("clean") && <button className="btn-secondary !min-h-[30px]" onClick={() => restore(v.number)} disabled={!!busy}>Use this</button>}</td></tr>))}</tbody></table></div>
      </Card>

      <Card title={`Preview (${preview.data ? `first ${preview.data.shown} of ${fmtNum(preview.data.total_rows)} rows` : "loading"})`}>
        {preview.data && (
          <div className="overflow-x-auto max-h-96"><table className="w-full"><thead><tr>{preview.data.columns.map((c) => <th key={c} className="th sticky top-0">{c}</th>)}</tr></thead>
            <tbody>{preview.data.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className="td">{v}</td>)}</tr>)}</tbody></table></div>
        )}
      </Card>
    </>
  );
}
