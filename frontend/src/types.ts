export type OrgInfo = { id: number; name: string; slug: string; plan: string; is_demo: boolean; dataset_limit?: number | null; dataset_count?: number; role: string; role_label: string; permissions: string[] };
export type GuestInfo = { expires_at: string; limits: { datasets: number; samples: number; upload_mb: number; ai_questions: number; exports: number; ttl_hours: number }; usage: { datasets: number; samples: number; ai_questions: number; exports: number } };
export type User = { id: number; email: string; full_name: string; email_verified: boolean; is_platform_admin: boolean; is_guest: boolean; guest?: GuestInfo | null; organizations: OrgInfo[] };

export type DatasetSummary = { id: string; name: string; source_filename: string; rows: number; columns: number; is_demo: boolean; quality_score: number | null; version: number | null; created_at: string; updated_at: string };
export type Quality = { version: number; total_rows: number; total_cols: number; duplicate_rows: number; missing_values: number; invalid_records: number; score: number; details: { columns: { name: string; dtype: string; missing: number; invalid: number; unique: number }[]; formula: string } };
export type DatasetDetail = DatasetSummary & {
  mapping: Record<string, string>;
  columns: { name: string; dtype: string }[];
  roles: { key: string; label: string; type: string }[];
  quality: Quality | null;
  suggestions?: { title: string; description: string; available: boolean; missing: string[] }[];
  versions: { number: number; kind: string; rows: number; note: string; created_at: string; is_current: boolean }[];
};

export type Kpi = { key: string; label: string; format: "number" | "integer" | "percent"; value: number | null; previous: number | null; change_pct: number | null; available: boolean; reason: string | null; note: string | null };
export type Period = { key: string; label: string; start: string; end: string; previous_start: string | null; previous_end: string | null; anchor: string; granularity: string; note: string };
export type Row = { name: string; revenue: number; share_pct: number; orders: number; profit: number | null; previous_revenue: number | null; change_pct: number | null };
export type Insight = { id: string; title: string; description: string; severity: "critical" | "warning" | "positive" | "info"; detected_on: string; supporting_data: Record<string, unknown>; suggested_action: string; why_it_matters?: string; possible_explanations?: string[]; confidence?: "high" | "medium" | "low"; limitations?: string };
export type Dashboard = {
  dataset: { id: string; name: string; is_demo: boolean };
  period: Period;
  kpis: Kpi[];
  series: { labels: string[]; revenue: number[]; previous_revenue: (number | null)[]; expenses?: number[]; profit?: number[] };
  customer_growth: { labels: string[]; new: number[]; returning: number[]; total: number[]; bucket: string } | null;
  top_products: Row[] | null; categories: Row[] | null; regions: Row[] | null; top_customers: Row[] | null;
  alerts: Insight[];
  rows_in_period: number;
  available_roles: string[];
};
export type Forecast = {
  metric: string; granularity: string; confidence: number; model: string;
  history: { labels: string[]; values: number[] };
  forecast: { period: string; value: number; lower: number; upper: number }[];
  metrics: { holdout_points: number; mae: number | null; mape_pct: number | null; trend_r2: number; backtest_folds: number; backtest_step: number };
  models_compared: { model: string; mae: number; mape_pct: number | null }[];
  assumptions: string[]; limitations: string[];
};
export type AssistantMessage = {
  id: number; question: string; tool: string; status: "answered" | "unsupported" | "unavailable";
  response: { answer: string; table?: { columns: string[]; rows: (string | number | null)[][] }; chart?: { type: string; labels: string[]; values: (number | null)[]; forecast?: (number | null)[]; label: string }; examples?: string[]; source?: string;
    direct_answer?: string; period?: { label?: string; start?: string; end?: string }; data_used?: { dataset: string; rows: number; columns: Record<string, string>; latest_date: string }; explanation?: string; recommendations?: string[]; limitations?: string[]; confidence?: "high" | "medium" | "low" };
};

export type Segments = { anchor: string; customers: number; k: number; silhouette: number; method: string; limitations: string[]; segments: { name: string; customers: number; customer_share_pct: number; revenue: number; revenue_share_pct: number; avg_recency_days: number; avg_purchases: number; avg_spend: number; examples: string[] }[] };
export type Churn = {
  anchor: string; horizon_days: number; model: string; reliable: boolean; warning: string | null; method: string; limitations: string[]; already_inactive: number;
  metrics: { auc: number; baseline_recency_auc: number; base_churn_rate_pct: number; top_decile_churn_rate_pct: number; lift: number | null; training_customers: number; validation_customers: number; models_compared: Record<string, number> };
  bands: { high: number; medium: number; low: number };
  customers: { customer: string; probability: number; recency_days: number; purchases: number; recent_purchases: number; spend: number }[];
  top_factors: { feature: string; importance: number }[];
};

export type Anomalies = { metric: string; days_checked: number; method: string; limitations: string[]; anomalies: { date: string; actual: number; expected: number; change_pct: number | null; direction: "high" | "low"; z: number }[]; series: { labels: string[]; values: number[]; expected: number[] } };
