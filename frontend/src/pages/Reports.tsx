import { useState } from "react";
import { download } from "../api";
import { Card, ErrorBox, FilterBar, NoDatasets, PageHeader, Spinner, useFilters, useToast } from "../ui";

const FORMATS: [string, string, string][] = [
  ["pdf", "PDF report", "A formatted summary with key metrics, tables and insights."],
  ["xlsx", "Excel workbook", "Separate sheets for summary, breakdowns, trend and insights."],
  ["csv", "CSV export", "Plain data you can open anywhere."],
];

const TYPES: [string, string][] = [["executive", "Executive summary"], ["sales", "Sales"], ["financial", "Financial"], ["customer", "Customer"], ["forecast", "Forecast"], ["quality", "Data quality"]];

export default function Reports() {
  const { datasets, error, f, setF, query, ready } = useFilters();
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [type, setType] = useState("executive");
  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Reports" /><NoDatasets /></>);

  const get = async (fmt: string) => {
    setBusy(fmt);
    try { await download(`/reports/export/?${query}&format=${fmt}&type=${type}`, `report.${fmt}`); toast("Report downloaded."); }
    catch (e: any) { toast(e.message, "err"); } finally { setBusy(""); }
  };
  return (
    <>
      <PageHeader title="Reports" sub="Reports contain real calculated figures and state the reporting period." actions={<FilterBar datasets={datasets} f={f} setF={setF} />} />
      <div className="mb-4 max-w-xs"><label className="label" htmlFor="rt">Report type</label><select id="rt" className="input" value={type} onChange={(e) => setType(e.target.value)}>{TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
      <div className="grid gap-4 md:grid-cols-3">
        {FORMATS.map(([k, t, d]) => (
          <Card key={k} title={t}>
            <p className="text-sm text-ink-soft min-h-[40px]">{d}</p>
            <button className="btn-primary mt-4 w-full" onClick={() => get(k)} disabled={!ready || !!busy}>{busy === k ? "Preparing…" : `Download ${k.toUpperCase()}`}</button>
          </Card>
        ))}
      </div>
      <p className="text-xs text-ink-faint mt-4">Every report lists its findings, recommendations and limitations. Scheduled reports and email delivery need a background worker and mail server. They are described in the deployment guide and are not part of this build.</p>
    </>
  );
}
