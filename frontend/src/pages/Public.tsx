import { FormEvent, ReactNode, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { Logo } from "./AuthPages";
import { useAuth } from "../auth";
import { useNavigate } from "react-router-dom";
import { ThemeButton } from "../ui";

const LINKS: [string, string][] = [["/", "Home"], ["/features", "Features"], ["/solutions", "Solutions"], ["/industries", "Industries"], ["/pricing", "Pricing"], ["/about", "About"], ["/contact", "Contact"]];

export function PublicLayout() {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-full flex flex-col bg-white">
      <header className="sticky top-0 z-30 bg-navy-900/95 backdrop-blur text-white">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center gap-6">
          <Link to="/" className="flex items-center gap-2 font-semibold text-lg"><Logo /> DataVista</Link>
          <nav className="hidden lg:flex gap-5 text-sm flex-1" aria-label="Site">
            {LINKS.map(([to, l]) => <NavLink key={to} to={to} end className={({ isActive }) => (isActive ? "text-white" : "text-blue-200 hover:text-white")}>{l}</NavLink>)}
          </nav>
          <div className="hidden lg:flex gap-2 ml-auto items-center"><ThemeButton className="!bg-transparent !text-white !border-navy-700" /><Link to="/login" className="btn text-white hover:bg-navy-800">Sign in</Link><Link to="/register" className="btn-primary">Start free</Link></div>
          <button className="lg:hidden ml-auto btn text-white border border-navy-700" aria-expanded={open} aria-label="Menu" onClick={() => setOpen((o) => !o)}>☰</button>
        </div>
        {open && (
          <nav className="lg:hidden px-4 pb-4 flex flex-col gap-1 text-sm" aria-label="Mobile">
            {LINKS.map(([to, l]) => <Link key={to} to={to} onClick={() => setOpen(false)} className="py-2 text-blue-100">{l}</Link>)}
            <div className="flex gap-2 pt-2"><Link to="/login" className="btn-secondary flex-1">Sign in</Link><Link to="/register" className="btn-primary flex-1">Start free</Link></div>
          </nav>
        )}
      </header>
      <main className="flex-1"><Outlet /></main>
      <footer className="bg-navy-950 text-blue-200 text-sm">
        <div className="max-w-6xl mx-auto px-4 py-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div><div className="flex items-center gap-2 text-white font-semibold"><Logo /> DataVista</div><p className="mt-3 text-blue-300">Business analytics for teams that keep their numbers in spreadsheets and databases.</p></div>
          <div><p className="text-white font-medium mb-2">Product</p><ul className="space-y-1"><li><Link to="/features">Features</Link></li><li><Link to="/solutions">Solutions</Link></li><li><Link to="/pricing">Pricing</Link></li></ul></div>
          <div><p className="text-white font-medium mb-2">Company</p><ul className="space-y-1"><li><Link to="/about">About</Link></li><li><Link to="/industries">Industries</Link></li><li><Link to="/contact">Contact</Link></li></ul></div>
          <div><p className="text-white font-medium mb-2">Account</p><ul className="space-y-1"><li><Link to="/login">Sign in</Link></li><li><Link to="/register">Create account</Link></li><li><Link to="/forgot-password">Forgot password</Link></li></ul></div>
        </div>
        <p className="border-t border-navy-800 text-center text-xs text-blue-300 py-4 px-4">© {new Date().getFullYear()} DataVista. All rights reserved.</p>
      </footer>
    </div>
  );
}

function Section({ title, sub, children, alt }: { title: string; sub?: string; children: ReactNode; alt?: boolean }) {
  return (
    <section className={alt ? "bg-surface-alt" : "bg-white"}>
      <div className="max-w-6xl mx-auto px-4 py-14 sm:py-16">
        <h2 className="text-2xl sm:text-3xl font-semibold text-navy-900 max-w-2xl">{title}</h2>
        {sub && <p className="text-ink-soft mt-3 max-w-2xl">{sub}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </section>
  );
}
function Grid({ items }: { items: [string, string][] }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {items.map(([t, d]) => <div key={t} className="card p-5"><h3 className="font-semibold text-navy-900">{t}</h3><p className="text-sm text-ink-soft mt-2">{d}</p></div>)}
    </div>
  );
}

const FEATURES: [string, string][] = [
  ["Upload and clean", "CSV, Excel and JSON files with automatic type detection, a data quality score and a preview of every cleaning step before it is applied."],
  ["Live dashboards", "Revenue, profit, expenses, orders, customers and average order value for any period, each compared with the one before it."],
  ["AI data analyst", "Ask questions in plain English. Answers come from vetted calculations on your own data, and the assistant says so when the data cannot support an answer."],
  ["Forecasting", "Trend and seasonal models with prediction intervals and measured error. Forecasts are refused when the history is too short."],
  ["Automated insights", "Revenue drops, rising cost ratios, declining products and unusual days, each with the numbers behind it and a suggested action."],
  ["Reports", "PDF, Excel and CSV reports that state the reporting period and contain the same figures as your dashboard."],
  ["Teams and roles", "Invite colleagues as Owner, Manager, Analyst, Employee or Viewer. Each company's data is isolated from every other company."],
  ["Audit trail", "Uploads, cleaning, exports, logins and role changes are recorded for owners to review."],
  ["Honest metrics", "If a metric cannot be calculated from the columns you have, DataVista says what is missing instead of showing a made-up number."],
];

function HeroActions() {
  const { startGuest } = useAuth();
  const nav = useNavigate();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const go = async () => {
    setBusy(true); setErr("");
    try { await startGuest(); nav("/app/datasets"); } catch (e: any) { setErr(e.message); setBusy(false); }
  };
  return (
    <div className="mt-8">
      <div className="flex flex-wrap gap-3">
        <button className="btn-primary !min-h-[46px] px-6" onClick={go} disabled={busy}>{busy ? "Preparing your workspace…" : "Continue as Guest"}</button>
        <Link to="/register" className="btn bg-white text-navy-900 hover:bg-blue-50 !min-h-[46px] px-6">Create Free Account</Link>
        <Link to="/login" className="btn bg-white/10 text-white border border-white/30 hover:bg-white/20 !min-h-[46px] px-6">Sign In</Link>
      </div>
      {err && <p className="text-sm text-red-200 mt-3" role="alert">{err}</p>}
    </div>
  );
}

export function Home() {
  return (
    <>
      <section className="bg-gradient-to-br from-navy-950 via-navy-900 to-navy-700 text-white">
        <div className="max-w-6xl mx-auto px-4 py-16 sm:py-24 grid gap-10 lg:grid-cols-2 items-center">
          <div>
            <p className="text-sm text-blue-200 font-medium">Try DataVista without signing up.</p>
            <h1 className="text-3xl sm:text-5xl font-semibold leading-tight mt-3">Turn Business Data Into Intelligent Decisions.</h1>
            <p className="text-blue-100 mt-5 max-w-xl">Upload your sales and finance data. DataVista cleans it, charts it, flags what changed and answers your questions with numbers you can trace back to your own records.</p>
            <HeroActions />
            <p className="text-xs text-blue-200 mt-3 max-w-md">Guest sessions are private, limited, and deleted automatically after 24 hours. Create a free account any time to keep your work.</p>
          </div>
          <div className="card p-4 !bg-white/95" aria-label="Product preview (illustrative)">
            <p className="text-xs text-ink-faint mb-3">Illustration of the dashboard layout, not real company data</p>
            <div className="grid grid-cols-3 gap-2">{["Revenue", "Profit", "Orders"].map((k) => <div key={k} className="rounded-lg bg-surface-alt p-3"><p className="text-[11px] text-ink-soft">{k}</p><div className="h-3 w-2/3 rounded bg-brand-100 mt-2" /></div>)}</div>
            <svg viewBox="0 0 300 110" className="w-full mt-3" role="img" aria-label="Sample trend line"><path d="M0 90 C40 80 60 60 100 62 S160 40 200 30 S260 20 300 10" fill="none" stroke="#6366F1" strokeWidth="3" /><path d="M0 90 C40 80 60 60 100 62 S160 40 200 30 S260 20 300 10 V110 H0Z" fill="#6366F1" opacity=".12" /></svg>
          </div>
        </div>
      </section>
      <Section title="How it works" sub="From a file on your computer to a decision in four steps.">
        <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[["Upload", "Drop in a CSV or Excel file, or open a sample dataset."], ["Check", "DataVista profiles the data, scores its quality and proposes cleaning you can preview."], ["Analyze", "Dashboards, forecasts, customer segments and insights, calculated from your rows."], ["Decide", "Ask the AI Analyst, then export a PDF, Excel or CSV report."]].map(([t, d], i) => (
            <li key={t} className="card p-5"><span className="text-xs font-semibold text-brand-600">Step {i + 1}</span><h3 className="font-semibold text-navy-900 mt-1">{t}</h3><p className="text-sm text-ink-soft mt-2">{d}</p></li>
          ))}
        </ol>
      </Section>
      <Section alt title="Everything between a spreadsheet and a decision" sub="One place to upload, check, analyze, forecast and report."><Grid items={FEATURES.slice(0, 6)} /></Section>
      <Section alt title="Ask questions, get calculated answers" sub="The assistant never writes free-form database queries and never invents statistics.">
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card p-5 space-y-3 text-sm">
            <p className="ml-auto w-fit bg-navy-900 text-white rounded-2xl px-4 py-2">Which region performed best this year?</p>
            <p className="bg-surface-alt rounded-2xl px-4 py-2">The answer is calculated from your dataset and states the exact period and figures used. Example layout only.</p>
          </div>
          <ul className="space-y-3 text-sm text-ink-soft">
            <li><b className="text-navy-900">Safe by design.</b> Questions map to a fixed set of analyses run inside your organization's data.</li>
            <li><b className="text-navy-900">Honest about gaps.</b> Missing cost or customer columns are named, not guessed around.</li>
            <li><b className="text-navy-900">Traceable.</b> Every answer shows the table behind it.</li>
          </ul>
        </div>
      </Section>
      <Section title="Built for many kinds of business"><Grid items={INDUSTRIES.slice(0, 3)} /></Section>
      <Section alt title="Start free, upgrade when you grow"><PricingCards /></Section>
      <Section title="Questions"><FaqList /></Section>
    </>
  );
}

export function Features() { return <Section title="Features" sub="What DataVista does today."><Grid items={FEATURES} /></Section>; }

export function Solutions() {
  return (
    <Section title="Solutions by team" sub="Analytics modules appear when your data contains the columns they need.">
      <Grid items={[
        ["Sales", "Revenue by product, category and region, order trends and average order value."],
        ["Finance", "Revenue against expenses, profit, margins and expense forecasting."],
        ["Customers", "New against returning customers, top customers and retention signals."],
        ["Operations", "Quantity trends and demand forecasts to plan stock."],
        ["Leadership", "A weekly view of what changed, why it likely changed, and what to do."],
        ["Roadmap", "HR, inventory and marketing modules need dedicated data fields and are planned next, not claimed here."],
      ]} />
    </Section>
  );
}

const INDUSTRIES: [string, string][] = [
  ["Retail and kirana", "Daily sales, fast and slow products, weekday patterns."], ["Distribution and wholesale", "Regional performance and customer concentration."],
  ["Restaurants and food", "Item mix, peak days and cost ratios."], ["Services and agencies", "Revenue and expense trends, client concentration."],
  ["E-commerce", "Orders, average order value, category growth."], ["Manufacturing", "Product revenue and demand forecasting."],
];
export function Industries() { return <Section title="Industries" sub="Any business that records sales or expenses with dates can use DataVista."><Grid items={INDUSTRIES} /></Section>; }

const PLANS: [string, string, string[]][] = [
  ["Free", "₹0", ["1 user", "3 datasets", "Core dashboards", "Limited AI questions"]],
  ["Starter", "Contact us", ["Up to 5 users", "25 datasets", "PDF and Excel reports"]],
  ["Professional", "Contact us", ["Up to 25 users", "Unlimited datasets", "Forecasting and insights"]],
  ["Enterprise", "Contact us", ["Custom users", "SSO and custom retention", "Priority support"]],
];
function PricingCards() {
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PLANS.map(([n, p, f]) => (
          <div key={n} className="card p-5 flex flex-col"><h3 className="font-semibold text-navy-900">{n}</h3><p className="text-2xl font-semibold mt-2">{p}</p>
            <ul className="text-sm text-ink-soft mt-4 space-y-1 flex-1">{f.map((x) => <li key={x}>✓ {x}</li>)}</ul>
            <Link to={n === "Free" ? "/register" : "/contact"} className={`${n === "Free" ? "btn-primary" : "btn-secondary"} mt-5`}>{n === "Free" ? "Start free" : "Talk to us"}</Link></div>
        ))}
      </div>
      <p className="text-xs text-ink-faint mt-3">Illustrative plan outline. Online payment is not enabled yet, so paid plans are arranged through the contact form.</p>
    </>
  );
}
export function Pricing() { return <Section title="Pricing" sub="Simple tiers that grow with your team."><PricingCards /></Section>; }

const FAQ: [string, string][] = [
  ["Is my data shared with other companies?", "No. Every query is scoped to your organization, and tests check that one company cannot read another's datasets."],
  ["Does the AI make up numbers?", "No. Answers are produced by fixed calculations over your data. If the data is not enough, the assistant explains what is missing."],
  ["Which files can I upload?", "CSV, TSV, XLSX, XLS and JSON."],
  ["Will cleaning overwrite my file?", "Never. Cleaning previews first and saves a new version. Your original upload is kept."],
];
function FaqList() {
  return <div className="max-w-3xl space-y-2">{FAQ.map(([q, a]) => <details key={q} className="card p-4"><summary className="font-medium cursor-pointer">{q}</summary><p className="text-sm text-ink-soft mt-2">{a}</p></details>)}</div>;
}

export function About() {
  return (
    <Section title="About DataVista" sub="We build analytics for teams without a dedicated data department.">
      <div className="max-w-2xl text-ink-soft space-y-4"><p>Most small and mid-sized companies already have the data they need. What they lack is time and a trained analyst to turn it into decisions.</p><p>DataVista cleans the data, calculates the figures, flags what moved, and shows its working, so a number on screen can always be traced to rows in your own file.</p></div>
    </Section>
  );
}

export function Contact() {
  const [sent, setSent] = useState(false);
  const submit = (e: FormEvent) => { e.preventDefault(); setSent(true); };
  return (
    <Section title="Contact us" sub="Tell us about your team and what you want to measure.">
      {sent ? <p className="card p-5 max-w-lg text-sm">Thanks. This build has no mail server configured, so the message was not transmitted. Wire the contact form to your support inbox before launch (see the deployment guide).</p> : (
        <form onSubmit={submit} className="card p-5 max-w-lg space-y-4">
          <div><label className="label" htmlFor="c-name">Name</label><input id="c-name" className="input" required /></div>
          <div><label className="label" htmlFor="c-email">Email</label><input id="c-email" type="email" className="input" required /></div>
          <div><label className="label" htmlFor="c-msg">Message</label><textarea id="c-msg" className="input !min-h-[110px] py-2" required /></div>
          <button className="btn-primary">Send message</button>
        </form>
      )}
    </Section>
  );
}
