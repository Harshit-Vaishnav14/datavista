# DataVista

Multi-tenant business analytics platform. Companies sign up, upload sales/finance data, and get cleaning, dashboards, automated insights, forecasts, a question-answering analyst and PDF/Excel/CSV reports. Every figure is calculated from the organization's own rows.

This is **Phase 1 plus the core of Phase 2**. See "What is and is not built" before you plan a launch.

## Stack

| Layer | Used |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts, React Router |
| Backend | Python, Django 5, Django REST Framework (token auth) |
| Data and ML | pandas, NumPy, SciPy, statsmodels, scikit-learn (Random Forest, logistic regression, K-Means) |
| Reports | reportlab (PDF), openpyxl (Excel), csv |
| Database | PostgreSQL (SQLite fallback for local trials) |
| Cache | Redis when `REDIS_URL` is set, in-process cache otherwise |
| Deploy | Docker, docker-compose, nginx, gunicorn |

## Folder structure

```
datavista/
  backend/
    datavista/        settings, urls, wsgi
    accounts/         users, organizations, memberships, roles, invitations, audit log
    datasets/         upload, parsing, typing, quality score, cleaning, versions, column mapping, demo data
    analytics/        engine (KPIs, periods, breakdowns), insights, forecast, ml (segments, churn)
    assistant/        question -> fixed analysis tools, conversation log
    reports/          CSV / XLSX / PDF builders and export endpoint
    tests/            35 API tests
    sample_data/      demo_sales.csv (synthetic)
  frontend/
    src/pages/        Public (marketing), AuthPages, Layout, Dashboard, Datasets, DatasetDetail,
                      Analytics, Insights, Forecast, Customers (ML), Assistant, Reports, Team, Settings
    src/api.ts        API client      src/auth.tsx   session + org context      src/ui.tsx   shared components
  docker-compose.yml  .env.example
```

## Run locally (no Docker)

Backend (Python 3.11+):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt            # psycopg is only needed for PostgreSQL
export DJANGO_DEBUG=1                       # local only; also enables a dev SECRET_KEY
python manage.py migrate
DEMO_PASSWORD='choose-a-password' python manage.py seed_demo    # optional demo workspace
python manage.py createsuperuser            # optional, for /admin/
python manage.py runserver 8000
```

Frontend (Node 20+):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to localhost:8000
```

Open http://localhost:5173, create an account (you become Company Owner), upload `backend/sample_data/demo_sales.csv`, then open Dashboard.
Verification and reset emails print to the backend console unless SMTP is configured.

## Run with Docker

```bash
cp .env.example .env     # set DJANGO_SECRET_KEY, POSTGRES_PASSWORD, ALLOWED_HOSTS, FRONTEND_URL
# For a trial over plain http://localhost:8080 also set SECURE_SSL_REDIRECT=0 and FRONTEND_URL=http://localhost:8080
docker compose up --build
docker compose exec backend python manage.py createsuperuser
```

The app is served on port 8080; nginx proxies `/api` and `/admin` to gunicorn. Put a TLS-terminating proxy or load balancer in front for production and keep `SECURE_SSL_REDIRECT=1`.

## Tests

```bash
cd backend && DJANGO_DEBUG=1 python manage.py test tests
cd frontend && npm run build        # type-checks, then builds
```

The suite (72 tests) also covers guest sessions: isolation between guests and from registered users, every limit, blocked team/org/audit endpoints, expiry and cleanup of rows and files, and migration into an account (including bad/expired tokens). `tests/test_ai.py` covers structured answers, the new tools, the LLM guards, all report types and drill-down. Earlier checks, with hand-computed expected values: login and password rules; that one company cannot read, list or delete another's data (including by forging `X-Org-Id`); each role's permissions; type detection and the quality score; preview-before-apply cleaning that keeps the original; KPI and period maths; unavailable metrics being flagged; forecast refusal on thin data, model comparison and interval ordering; segments covering every customer; a churn model that must beat chance on unseen customers and warns when there is no signal; ML refusal without customers or history; assistant answers, refusals and follow-ups; CSV/XLSX/PDF content; audit entries.

## How the numbers work

* Relative periods (Last 30 days, This month, ...) end on the **latest date in the dataset**, so historical uploads still show something. The period and its comparison window are returned with every response and shown on screen.
* A metric whose column is not mapped is returned as `available: false` with a reason. Nothing is estimated. Conversion rate is always unavailable for sales data.
* Dates written year-first (2026-06-11) are read as year-month-day. Other layouts (11/06/2026) are read day-first.
* Data quality score = 100 × (1 − 0.4·duplicate-row share − 0.4·missing-cell share − 0.2·invalid-cell share).
* Forecasts: three models compete (linear trend, Holt-Winters, and a hybrid of linear trend plus a Random Forest on lagged residuals and season position). Each is scored on up to three rolling backtests, repeatedly fitted on the past and asked to predict periods it has not seen. The lowest-error model forecasts, 90% intervals are shown, and forecasting is refused with fewer than 6 months (or 30 days) of history. With short history the simple linear trend usually wins.
* Customer segments: recency, frequency and spend (log-scaled) are grouped with K-Means; the number of groups (3 to 5) is chosen by silhouette score. Needs a mapped customer column and at least 30 customers.
* Churn risk: a customer who bought in the last N days (default 60) is labelled as churned if they do not buy in the next N. The model (logistic regression or Random Forest, whichever scores better) is trained on one past period and validated on a later one, then refitted on both to rate customers today. The screen shows AUC, the churn rate among the riskiest tenth against the overall rate, and the score of the trivial rule "days since last purchase". If AUC is below 0.65 the screen says not to rely on it. Needs 4x the window in history. Customers named blank or 'Unknown' are ignored.
* The assistant maps a question to one of nine fixed analyses (total, rank, compare periods, explain change, declining products, trends, forecast, churn, segments). It never writes SQL and never calls a language model, so it cannot invent a number. Questions outside those analyses are declined with examples.

## Guest mode (no sign-up)

`POST /api/guest/start/` creates a throw-away guest user with a **private** temporary organization. The browser keeps a random token (`Authorization: Guest <token>`); only its SHA-256 digest is stored. Nothing is shared between guests and no guest ever touches a registered organization.

| Limit (env var) | Default | Enforced in |
|---|---|---|
| `GUEST_MAX_DATASETS` uploaded files | 2 | dataset upload view |
| `GUEST_MAX_SAMPLES` built-in samples (not counted as uploads) | 2 | samples view |
| `GUEST_MAX_UPLOAD_MB` | 10 | dataset upload view |
| `GUEST_MAX_AI_QUESTIONS` | 10 | assistant view (atomic counter) |
| `GUEST_MAX_EXPORTS` | 3 | report view (atomic counter) |
| `GUEST_TTL_HOURS` | 24 | token check and cleanup |

Guests have the `guest` role: view, assistant, export, upload, clean, delete on their own data. Team, invitations, organization creation, audit log and platform stats return 403. Guest files are written to `MEDIA_ROOT/guest_tmp/org_<id>/` and are never served by Django or nginx. Expired sessions are rejected (401) immediately and deleted, with their files, by `python manage.py cleanup_guests` (the `guest-cleanup` compose service runs it hourly; it also runs whenever a new guest starts). Dataset ids in every URL are random UUIDs (`public_id`), not row numbers.

**Moving guest data into an account:** after registering or signing in, call `POST /api/guest/migrate/` with your normal `Authorization: Token ...` plus `X-Guest-Token: <guest token>` (the app does this from a banner). The guest token is the proof of ownership; expired or unknown tokens are refused, a guest cannot migrate, and you need upload rights in the destination organization. Uploaded datasets (not samples) are moved with their files and the guest session is then deleted.

## Admin panel and free plan

* **Free plan:** every feature is included. A registered organization on the free plan can store `FREE_MAX_DATASETS` (default 4) datasets; guests get 2. Paid plans are unlimited. Enforced in the upload view; shown in the app as "x of 4 used".
* **Admin panel:** a hidden page at `/app/admin`. It is not linked from any public page and appears in the menu only for platform administrators; the API (`/api/platform/stats/`, `/api/platform/users/`) returns 403 to everyone else. It shows user and organization counts, sign-ups per day, plan split, and a user table where an administrator can suspend/re-activate an account or change its plan. It never exposes dataset contents.
* **Creating the administrator:** set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` (never commit the password) and run `python manage.py create_admin`. The Docker image runs it at every start, so changing the env values and restarting updates the account. Nothing is hardcoded.

## AI Analyst

Questions are mapped to a fixed set of 15 tools (totals incl. profit margin, rankings, period comparison, explain change, declining products, trends, forecast, churn, segments, business problems, how to improve revenue, **business summary**, **best month/weekday**, **unusual days**, **help**). Every answer carries `direct_answer`, `supporting_figures`, `period`, `data_used`, `explanation`, `recommendations`, `limitations` and `confidence`. Insights add `why_it_matters`, a separate `possible_explanations` list (hypotheses, not facts), and `confidence`.

Optional language model: set `LLM_PROVIDER=anthropic`, `LLM_API_KEY`, `LLM_MODEL`. The model (a) routes a question the keyword router cannot understand to an allow-listed tool with validated parameters, and (b) rewrites the explanation of a result that has already been calculated. It never sees raw rows, and a rewrite is discarded if it contains any number not in the verified result. Without a key everything runs rule-based. The guard logic is unit-tested with a stub transport; **the live API call itself has not been exercised in this build.**

## Roles

| Role | View | AI analyst | Export | Upload / clean | Delete data | Invite | Members, audit |
|---|---|---|---|---|---|---|---|
| Company Owner | yes | yes | yes | yes | yes | yes | yes |
| Manager | yes | yes | yes | yes | yes | yes | no |
| Data Analyst | yes | yes | yes | yes | no | no | no |
| Employee | yes | yes | no | no | no | no | no |
| Viewer | yes | no | no | no | no | no | no |
| Guest (temporary workspace only) | yes | yes | yes | yes | yes | no | no |

Super Admin is a Django superuser. It can use `/admin/` and `GET /api/platform/stats/` (counts only). No API gives a platform admin access to a company's datasets.

## API reference

All paths are under `/api`. Authenticate with `Authorization: Token <key>`. Send `X-Org-Id: <id>` to choose among organizations you belong to (default: your first). Errors are `{"error": "..."}`. Dataset ids are UUIDs. Guest requests use `Authorization: Guest <token>` and no `X-Org-Id`. Analytics endpoints take `dataset=<uuid>` and `range=today|last_7_days|last_30_days|this_month|last_month|this_quarter|last_quarter|this_year|last_year|all|custom` (custom also needs `start` and `end`, YYYY-MM-DD).

| Method and path | Purpose | Needs |
|---|---|---|
| POST `/auth/register/` | email, password, organization_name, full_name | none |
| POST `/auth/login/`, `/auth/logout/` | token in, token out | none / login |
| GET, PATCH `/auth/me/` | profile and organizations with permissions | login |
| POST `/auth/verify-email/` | uid, token | none |
| POST `/auth/password-reset/`, `/auth/password-reset/confirm/` | request / complete reset | none |
| GET, POST `/orgs/` | list / create organization | login |
| GET `/orgs/members/` | members, pending invites, roles | view |
| PATCH, DELETE `/orgs/members/<id>/` | change role / remove | manage_members |
| POST `/orgs/invitations/`, `/invitations/accept/` | invite / accept | invite / login |
| GET, POST `/datasets/` | list / upload (multipart `file`) | view / upload |
| GET, DELETE `/datasets/<id>/` | detail with columns, quality, versions / delete | view / delete |
| GET `/datasets/<id>/preview/?limit=` | first rows | view |
| PATCH `/datasets/<id>/mapping/` | `{mapping: {role: column}}` | clean |
| POST `/datasets/<id>/clean/` | `{options, apply}`; preview unless `apply: true` | clean |
| POST `/datasets/<id>/versions/<n>/restore/` | use an earlier version | clean |
| GET `/datasets/imports/` | import log | view |
| POST `/guest/start/` | create guest session, returns token, expiry, limits, usage (rate limited) | none |
| GET, DELETE `/guest/session/` | usage / end session and delete its data | guest |
| GET, POST `/guest/samples/` | list / add a sample dataset `{sample: retail\|regional}` | guest |
| POST `/guest/migrate/` | move guest datasets into the caller's organization (`X-Guest-Token`) | login + upload |
| GET `/analytics/anomalies/?metric=` | unusual days (weekday-adjusted robust z-score + IsolationForest) | view |
| GET `/platform/users/`, PATCH `/platform/users/<id>/` | admin: user list; suspend / change plan | superuser |
| GET `/analytics/drilldown/?dimension=&value=` | monthly trend and splits behind one bar | view |
| GET `/analytics/dashboard/` | KPIs, series, breakdowns, alerts | view |
| GET `/analytics/breakdown/?dimension=product\|category\|region\|customer` | ranked table | view |
| GET `/analytics/insights/` | insights with supporting data | view |
| GET `/analytics/forecast/?metric=&periods=` | forecast with intervals and backtest error | view |
| GET `/analytics/segments/` | RFM + K-Means customer segments | view |
| GET `/analytics/churn/?horizon=60` | churn risk with validation metrics | view |
| POST `/assistant/ask/` | `{dataset, question, conversation_id?}` | assistant |
| GET `/assistant/conversations/`, `/assistant/conversations/<id>/` | history | assistant |
| GET `/reports/export/?format=pdf\|xlsx\|csv&type=executive\|sales\|financial\|customer\|forecast\|quality` | download report with findings, recommendations, limitations | export |
| GET `/audit/` | organization audit log | audit |
| GET `/platform/stats/` | counts only | superuser |

## Security notes

* Guest isolation, limits and expiry are enforced on the server and covered by `tests/test_guest.py`; the frontend only displays them.

* Every tenant query filters by the organization taken from the caller's own memberships. The `X-Org-Id` header only selects among them; naming another company returns 403.
* Passwords use Django's PBKDF2 hashing with the standard validators. Login, register and reset endpoints are rate limited, as are assistant questions.
* Uploads are checked by extension and size, parsed with pandas only (nothing is executed), limited in rows and columns, and stored outside the web root. The original upload is kept untouched.
* Set `DJANGO_DEBUG=0` in production. The app refuses to start without `DJANGO_SECRET_KEY` unless debug is on. With debug off it enables HTTPS redirect, secure cookies and HSTS.
* Encryption at rest is a deployment concern (encrypted volumes and database storage); the app does not add its own layer.

## What is and is not built

Added in the platform upgrade (tested): guest mode, UUID dataset ids, structured AI answers with business-problem and improvement tools, optional guarded LLM layer, enriched insights, six report types with findings/recommendations/limitations and a trend chart in PDF, suggested analyses per dataset, drill-down, dark mode, skeleton loaders, chart PNG export, lazy-loaded routes, landing page with guest entry.

Built and tested earlier: customer segmentation, churn prediction and ML-backed forecasting; registration, login, verification and reset flow, organizations, five tenant roles, invitations, audit log; CSV/TSV/XLSX/XLS/JSON upload, type detection, quality score, column mapping, preview-then-apply cleaning, version history and restore, import log; dashboard with 8 KPIs and period comparison, breakdowns, customer growth, alerts; seven insight rules; forecasting; the rule-based assistant; PDF/Excel/CSV reports; the public marketing site; responsive app shell with collapsible sidebar and organization switcher.

**Not built in this round** (do not rely on them):

* Two-factor authentication, session list, API keys, data retention settings, backup tooling.
* Celery workers and scheduled reports or email delivery of reports. Processing runs inside the request, which is fine for files up to a few hundred thousand rows.
* Database, Google Sheets and REST API connectors, and dataset refresh.
* Subscriptions, usage limits, billing and plan changes. The pricing page is an outline and no payment is simulated.
* HR, inventory and marketing analytics modules. They need their own data fields; the dashboard covers sales and finance.
* Saved dashboards and analysis history, report templates, in-app notification centre, a dedicated Super Admin dashboard.
* Expense-breakdown and cash-flow analytics, operational/inventory analytics, product-level demand forecasting.
* Background processing for heavy analytics (runs in the request) and caching beyond the optional Redis cache.
* Chart PNG export exists on the Analytics page only; drill-down is limited to that page.
* Conversation and organization ids are still integers (datasets use UUIDs).
* The real language-model call has not been run against the live API.
* Contact form delivery (it does not send mail until you wire it to your inbox).
* Automated browser tests for the frontend. It was type-checked, built and checked by hand in desktop and phone widths.

Suggested next ML steps: product-level demand forecasts, cross-validated tuning and scheduled retraining once background jobs exist.

Suggested next phase: background jobs and scheduled reports, connectors, billing, 2FA, then the remaining analytics modules.
#   d a t a v i s t a  
 