import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Navigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Card, CHART_COLORS, ErrorBox, fmtNum, Hint, PageHeader, Spinner, useLoad, useToast } from "../ui";

type Stats = { organizations: number; users: number; datasets: number; plans: Record<string, number>; active_guests: number; guest_datasets: number; signups: { labels: string[]; values: number[] } };
type Row = { id: number; email: string; full_name: string; joined: string; last_login: string | null; is_active: boolean; is_admin: boolean; plan: string | null; organization: string | null; datasets: number };

const when = (s: string | null) => (s ? new Date(s).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "never");

// Hidden page: not linked from public pages, and only shown in the menu for platform administrators.
export default function Admin() {
  const { user } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const stats = useLoad<Stats>(user?.is_platform_admin ? "/platform/stats/" : null);
  const users = useLoad<{ users: Row[] }>(user?.is_platform_admin ? `/platform/users/?q=${encodeURIComponent(q)}` : null);
  if (!user?.is_platform_admin) return <Navigate to="/app" replace />;

  const patch = async (id: number, body: object, msg: string) => {
    try { await api(`/platform/users/${id}/`, { method: "PATCH", body }); toast(msg); users.reload(); stats.reload(); } catch (e: any) { toast(e.message, "err"); }
  };
  const s = stats.data;
  const tiles: [string, number | string, string][] = s ? [
    ["Registered users", s.users, "from-indigo-500 to-violet-500"], ["Organizations", s.organizations, "from-sky-500 to-cyan-500"],
    ["Datasets stored", s.datasets, "from-emerald-500 to-teal-500"], ["Guests online now", s.active_guests, "from-amber-500 to-orange-500"],
  ] : [];
  const plans = s ? Object.entries(s.plans).map(([name, value]) => ({ name, value })).filter((p) => p.value > 0) : [];

  return (
    <>
      <PageHeader title="Admin panel" sub="Platform overview. You can see who uses DataVista and how much, but never anyone's dataset contents." />
      {stats.loading && <Spinner />}
      {stats.error && <ErrorBox message={stats.error} onRetry={stats.reload} />}
      {s && (
        <div className="space-y-4 fade-in">
          <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
            {tiles.map(([l, v, c]) => <div key={l} className={`rounded-2xl p-4 text-white bg-gradient-to-br ${c} shadow-card`}><p className="text-xs text-white/80">{l}</p><p className="text-3xl font-semibold mt-1 tabular-nums">{fmtNum(Number(v))}</p></div>)}
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card title="New sign-ups, last 30 days" className="lg:col-span-2">
              <Hint>How many people created an account each day.</Hint>
              <div className="h-56"><ResponsiveContainer><BarChart data={s.signups.labels.map((l, i) => ({ label: l.slice(5), n: s.signups.values[i] }))}>
                <CartesianGrid stroke="#E4E6F7" vertical={false} /><XAxis dataKey="label" tick={{ fontSize: 10, fill: "#8486A6" }} minTickGap={20} /><YAxis allowDecimals={false} tick={{ fontSize: 10, fill: "#8486A6" }} width={28} />
                <Tooltip /><Bar dataKey="n" name="Sign-ups" fill="#6366F1" radius={[4, 4, 0, 0]} />
              </BarChart></ResponsiveContainer></div>
            </Card>
            <Card title="Plans">
              <Hint>How many organizations are on each plan.</Hint>
              <div className="h-40"><ResponsiveContainer><PieChart><Pie data={plans} dataKey="value" nameKey="name" innerRadius="55%" outerRadius="90%" stroke="none" paddingAngle={3}>{plans.map((_, i) => <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div>
              <ul className="text-sm mt-2 space-y-1">{plans.map((p, i) => <li key={p.name} className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: CHART_COLORS[i % CHART_COLORS.length] }} /><span className="capitalize flex-1">{p.name}</span><b>{p.value}</b></li>)}</ul>
              <p className="text-xs text-ink-faint mt-3">Guest datasets right now: {s.guest_datasets} (deleted automatically after 24 hours).</p>
            </Card>
          </div>
          <Card title="Users" right={<div><label className="sr-only" htmlFor="uq">Search users</label><input id="uq" className="input !min-h-[34px] w-56" placeholder="Search email or name" value={q} onChange={(e) => setQ(e.target.value)} /></div>}>
            {users.error && <ErrorBox message={users.error} onRetry={users.reload} />}
            <div className="overflow-x-auto"><table className="w-full">
              <thead><tr><th className="th">User</th><th className="th">Organization</th><th className="th">Plan</th><th className="th text-right">Datasets</th><th className="th">Joined</th><th className="th">Last login</th><th className="th">Status</th><th className="th">Actions</th></tr></thead>
              <tbody>{users.data?.users.map((u) => (
                <tr key={u.id}>
                  <td className="td"><div className="font-medium">{u.full_name || "(no name)"} {u.is_admin && <Badge tone="blue">admin</Badge>}</div><div className="text-xs text-ink-soft">{u.email}</div></td>
                  <td className="td">{u.organization ?? "–"}</td>
                  <td className="td">{u.plan && !u.is_admin ? <select aria-label={`Plan for ${u.email}`} className="input !min-h-[30px] !py-0 w-32" value={u.plan} onChange={(e) => patch(u.id, { plan: e.target.value }, "Plan updated.")}>{["free", "starter", "professional", "enterprise"].map((p) => <option key={p}>{p}</option>)}</select> : (u.plan ?? "–")}</td>
                  <td className="td text-right tabular-nums">{u.datasets}</td>
                  <td className="td">{when(u.joined)}</td><td className="td">{when(u.last_login)}</td>
                  <td className="td"><Badge tone={u.is_active ? "green" : "red"}>{u.is_active ? "active" : "suspended"}</Badge></td>
                  <td className="td">{!u.is_admin && <button className="btn-secondary !min-h-[30px] !px-2 text-xs" onClick={() => patch(u.id, { is_active: !u.is_active }, u.is_active ? "User suspended." : "User re-activated.")}>{u.is_active ? "Suspend" : "Re-activate"}</button>}</td>
                </tr>
              ))}</tbody>
            </table></div>
          </Card>
        </div>
      )}
    </>
  );
}
