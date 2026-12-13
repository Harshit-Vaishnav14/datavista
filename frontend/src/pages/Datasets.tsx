import { DragEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import type { DatasetSummary } from "../types";
import { Badge, Card, Empty, ErrorBox, fmtDate, fmtNum, PageHeader, Spinner, useLoad, useToast } from "../ui";

export default function Datasets() {
  const { can, isGuest, user, refresh, org } = useAuth();
  const toast = useToast();
  const list = useLoad<DatasetSummary[]>("/datasets/");
  const imports = useLoad<{ id: number; filename: string; status: string; message: string; created_at: string }[]>("/datasets/imports/");
  const [busy, setBusy] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const upload = async (files: FileList | File[]) => {
    for (const file of Array.from(files)) {
      setBusy(`Uploading ${file.name}`);
      const form = new FormData();
      form.append("file", file);
      try { await api("/datasets/", { form }); toast(`${file.name} uploaded.`); }
      catch (e: any) { toast(`${file.name}: ${e.message}`, "err"); }
    }
    setBusy(""); list.reload(); imports.reload(); refresh();
  };
  const addSample = async (key: string) => {
    setBusy("Creating sample");
    try { await api("/guest/samples/", { body: { sample: key } }); toast("Sample dataset ready."); }
    catch (e: any) { toast(e.message, "err"); }
    setBusy(""); list.reload(); refresh();
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (can("upload") && e.dataTransfer.files.length) upload(e.dataTransfer.files); };

  return (
    <>
      <PageHeader title="Datasets" sub="Upload business data. Your original file is always kept; cleaning creates a new version." />
      {can("upload") ? (
        <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={onDrop}
          className={`card border-2 border-dashed p-8 text-center mb-5 ${over ? "border-brand-500 bg-brand-50" : ""}`}>
          <p className="font-medium text-navy-900">Drag and drop files here</p>
          <p className="text-sm text-ink-soft mt-1">CSV, TSV, XLSX, XLS or JSON. You can select several files.{isGuest && user?.guest ? ` Guests: up to ${user.guest.limits.datasets} files, ${user.guest.limits.upload_mb} MB each.` : ""}</p>
          <input ref={input} type="file" multiple accept=".csv,.tsv,.txt,.xlsx,.xls,.json" className="sr-only" id="file-in" onChange={(e) => e.target.files && upload(e.target.files)} />
          <button className="btn-primary mt-4" onClick={() => input.current?.click()} disabled={!!busy}>{busy || "Choose files"}</button>
        </div>
      ) : <p className="text-sm text-ink-soft mb-4">Your role can view datasets but not upload them.</p>}

      {!isGuest && org?.dataset_limit != null && (
        <p className="text-sm rounded-lg bg-brand-50 text-brand-700 px-3 py-2 mb-4">Free plan: <b>{org.dataset_count} of {org.dataset_limit}</b> datasets used. Every feature is included.</p>
      )}
      {isGuest && (
        <Card title="Try a sample dataset" className="mb-5">
          <p className="text-sm text-ink-soft">No file handy? Explore with built-in synthetic data. Samples do not count toward your {user?.guest?.limits.datasets} upload limit.</p>
          <div className="flex flex-wrap gap-2 mt-3">
            <button className="btn-secondary" disabled={!!busy} onClick={() => addSample("retail")}>Retail sales (2 years, with customers)</button>
            <button className="btn-secondary" disabled={!!busy} onClick={() => addSample("regional")}>Regional company (revenue and cost)</button>
          </div>
        </Card>
      )}
      {list.loading && <Spinner />}
      {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
      {list.data && list.data.length === 0 && <Empty title="No datasets yet">Upload your first file to see its quality summary, charts and insights.</Empty>}
      {list.data && list.data.length > 0 && (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full"><thead><tr><th className="th">Name</th><th className="th text-right">Rows</th><th className="th text-right">Columns</th><th className="th">Quality</th><th className="th">Version</th><th className="th">Updated</th></tr></thead>
              <tbody>{list.data.map((d) => (
                <tr key={d.id}>
                  <td className="td"><Link className="text-brand-600 font-medium" to={`/app/datasets/${d.id}`}>{d.name}</Link> {d.is_demo && <Badge tone="amber">sample</Badge>}<div className="text-xs text-ink-faint">{d.source_filename}</div></td>
                  <td className="td text-right tabular-nums">{fmtNum(d.rows)}</td><td className="td text-right tabular-nums">{d.columns}</td>
                  <td className="td">{d.quality_score === null ? "–" : <Badge tone={d.quality_score >= 90 ? "green" : d.quality_score >= 70 ? "amber" : "red"}>{d.quality_score}%</Badge>}</td>
                  <td className="td">v{d.version}</td><td className="td">{fmtDate(d.updated_at)}</td>
                </tr>))}</tbody></table>
          </div>
        </Card>
      )}

      {imports.data && imports.data.length > 0 && (
        <Card title="Import log" className="mt-5">
          <ul className="divide-y divide-surface-line text-sm">{imports.data.slice(0, 10).map((i) => (
            <li key={i.id} className="py-2 flex flex-wrap items-center gap-2"><Badge tone={i.status === "success" ? "green" : "red"}>{i.status}</Badge><span className="font-medium">{i.filename}</span><span className="text-ink-soft">{i.message}</span><span className="ml-auto text-xs text-ink-faint">{fmtDate(i.created_at)}</span></li>
          ))}</ul>
        </Card>
      )}
    </>
  );
}
