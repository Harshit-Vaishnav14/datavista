import type { Insight, Period } from "../types";
import { Badge, Card, Empty, ErrorBox, FilterBar, NoDatasets, PageHeader, severityTone, Spinner, useFilters, useLoad } from "../ui";

export default function Insights() {
  const { datasets, error, f, setF, query, ready } = useFilters();
  const { data, error: err, loading, reload } = useLoad<{ period: Period; insights: Insight[] }>(ready ? `/analytics/insights/?${query}` : null);
  if (error) return <ErrorBox message={error} />;
  if (!datasets) return <Spinner />;
  if (!datasets.length) return (<><PageHeader title="Insights" /><NoDatasets /></>);
  return (
    <>
      <PageHeader title="Automated insights" sub="Every insight is a rule applied to your rows, with the numbers that triggered it." actions={<FilterBar datasets={datasets} f={f} setF={setF} />} />
      {loading && <Spinner />}
      {err && <ErrorBox message={err} onRetry={reload} />}
      {data && !loading && (data.insights.length === 0 ? <Empty title="Nothing unusual found">No rule was triggered for {data.period.start} to {data.period.end}.</Empty> : (
        <div className="space-y-3">
          {data.insights.map((i) => (
            <Card key={i.id}>
              <div className="flex flex-wrap items-center gap-2"><Badge tone={severityTone(i.severity)}>{i.severity}</Badge><Badge tone="blue">measured</Badge><h2 className="font-semibold text-navy-900">{i.title}</h2><span className="ml-auto text-xs text-ink-faint">Detected on {i.detected_on}</span></div>
              <p className="text-sm text-ink-soft mt-2">{i.description}</p>
              {i.why_it_matters && <p className="text-sm mt-2"><span className="font-medium">Why it matters:</span> {i.why_it_matters}</p>}
              <p className="text-sm mt-2"><span className="font-medium">Next action:</span> {i.suggested_action}</p>
              {!!i.possible_explanations?.length && <p className="text-sm text-ink-soft mt-2"><span className="font-medium text-ink">Possible explanations (not proven by the data):</span> {i.possible_explanations.join("; ")}.</p>}
              {i.confidence && <p className="text-xs text-ink-faint mt-2">Confidence: {i.confidence}. {i.limitations}</p>}
              <details className="mt-2"><summary className="text-xs text-brand-600 cursor-pointer">Supporting data</summary>
                <pre className="text-xs bg-surface-alt rounded-lg p-3 mt-2 overflow-x-auto">{JSON.stringify(i.supporting_data, null, 2)}</pre></details>
            </Card>
          ))}
        </div>
      ))}
    </>
  );
}
