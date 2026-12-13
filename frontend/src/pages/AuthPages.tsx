import { FormEvent, ReactNode, useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { ErrorBox } from "../ui";
import type { User } from "../types";

function Shell({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return (
    <div className="min-h-full flex flex-col items-center justify-center px-4 py-10 bg-gradient-to-b from-navy-950 to-navy-800">
      <Link to="/" className="flex items-center gap-2 text-white font-semibold text-xl mb-6"><Logo /> DataVista</Link>
      <div className="w-full max-w-md bg-white rounded-2xl shadow-xl p-6 sm:p-8">
        <h1 className="text-xl font-semibold text-navy-900">{title}</h1>
        {sub && <p className="text-sm text-ink-soft mt-1">{sub}</p>}
        <div className="mt-5">{children}</div>
      </div>
    </div>
  );
}
export function Logo() {
  return (
    <span className="inline-grid place-items-center h-8 w-8 rounded-lg bg-brand-500" aria-hidden="true">
      <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="#fff" strokeWidth="2.2" strokeLinecap="round"><path d="M3 16V9M8 16V4M13 16v-5M18 16V7" /></svg>
    </span>
  );
}
function Field({ id, label, ...p }: { id: string; label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return <div><label className="label" htmlFor={id}>{label}</label><input id={id} className="input" {...p} /></div>;
}

export function Login() {
  const { user, signIn } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState(""); const [password, setPassword] = useState("");
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/app" replace />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { const r = await api<{ token: string; user: User }>("/auth/login/", { body: { email, password } }); signIn(r.token, r.user); nav("/app"); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Shell title="Sign in" sub="Welcome back to DataVista.">
      <form onSubmit={submit} className="space-y-4">
        {err && <ErrorBox message={err} />}
        <Field id="email" label="Work email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <div className="flex justify-between text-sm"><Link className="text-brand-600" to="/forgot-password">Forgot password?</Link><Link className="text-brand-600" to="/register">Create account</Link></div>
      </form>
    </Shell>
  );
}

export function Register() {
  const { user, signIn } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", email: "", organization_name: "", password: "" });
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/app" replace />;
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { const r = await api<{ token: string; user: User }>("/auth/register/", { body: f }); signIn(r.token, r.user); nav("/app/datasets"); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Shell title="Create your workspace" sub="You become the owner of a private company workspace.">
      <form onSubmit={submit} className="space-y-4">
        {err && <ErrorBox message={err} />}
        <Field id="name" label="Your name" autoComplete="name" value={f.full_name} onChange={set("full_name")} />
        <Field id="org" label="Company name" required value={f.organization_name} onChange={set("organization_name")} />
        <Field id="email" label="Work email" type="email" autoComplete="email" required value={f.email} onChange={set("email")} />
        <Field id="password" label="Password (8+ characters)" type="password" autoComplete="new-password" required minLength={8} value={f.password} onChange={set("password")} />
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
        <p className="text-sm text-center">Already have an account? <Link className="text-brand-600" to="/login">Sign in</Link></p>
      </form>
    </Shell>
  );
}

export function Forgot() {
  const [email, setEmail] = useState(""); const [done, setDone] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { const r = await api<{ detail: string }>("/auth/password-reset/", { body: { email } }); setDone(r.detail); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Shell title="Reset your password" sub="Enter your email and we will send a reset link.">
      {done ? <p className="text-sm text-emerald-700">{done}</p> : (
        <form onSubmit={submit} className="space-y-4">
          {err && <ErrorBox message={err} />}
          <Field id="email" label="Email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className="btn-primary w-full" disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>
        </form>
      )}
      <p className="text-sm mt-4"><Link className="text-brand-600" to="/login">Back to sign in</Link></p>
    </Shell>
  );
}

export function ResetPassword() {
  const [p] = useSearchParams(); const nav = useNavigate();
  const [password, setPassword] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { await api("/auth/password-reset/confirm/", { body: { uid: p.get("uid"), token: p.get("token"), password } }); nav("/login"); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Shell title="Choose a new password">
      <form onSubmit={submit} className="space-y-4">
        {err && <ErrorBox message={err} />}
        <Field id="pw" label="New password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Saving…" : "Update password"}</button>
      </form>
    </Shell>
  );
}

export function VerifyEmail() {
  const [p] = useSearchParams(); const { refresh } = useAuth();
  const [state, setState] = useState<"working" | "ok" | string>("working");
  useEffect(() => {
    api("/auth/verify-email/", { body: { uid: p.get("uid"), token: p.get("token") } }).then(() => { setState("ok"); refresh(); }).catch((e) => setState(e.message));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Shell title="Email verification">
      {state === "working" ? <p className="text-sm">Checking your link…</p> : state === "ok" ? <p className="text-sm text-emerald-700">Your email is verified.</p> : <ErrorBox message={state} />}
      <p className="text-sm mt-4"><Link className="text-brand-600" to="/app">Go to the app</Link></p>
    </Shell>
  );
}

export function AcceptInvite() {
  const [p] = useSearchParams(); const { user, loading, refresh } = useAuth(); const nav = useNavigate();
  const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (loading) return null;
  if (!user) return <Navigate to={`/login`} replace />;
  const accept = async () => {
    setBusy(true); setErr("");
    try { await api("/invitations/accept/", { body: { token: p.get("token") } }); await refresh(); nav("/app"); }
    catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };
  return (
    <Shell title="Join a workspace" sub={`Signed in as ${user.email}. The invitation must have been sent to this address.`}>
      {err && <ErrorBox message={err} />}
      <button className="btn-primary w-full mt-4" onClick={accept} disabled={busy}>{busy ? "Joining…" : "Accept invitation"}</button>
    </Shell>
  );
}
