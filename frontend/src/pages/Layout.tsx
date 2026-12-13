import { Suspense, useState } from "react";
import { Link, NavLink, Navigate, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { api } from "../api";
import { Logo } from "./AuthPages";
import { Spinner, ThemeButton, useToast } from "../ui";
import { session } from "../api";

const NAV: { to: string; label: string; icon: string; perm?: string; account?: boolean; admin?: boolean }[] = [
  { to: "/app", label: "Dashboard", icon: "M3 13h8V3H3zM13 21h8V11h-8zM3 21h8v-6H3zM13 3v6h8V3z" },
  { to: "/app/datasets", label: "Datasets", icon: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zM4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" },
  { to: "/app/analytics", label: "Analytics", icon: "M4 20V10M10 20V4M16 20v-8M22 20H2" },
  { to: "/app/insights", label: "Insights", icon: "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.2 1 2V17h6v-.3c0-.8.4-1.5 1-2A7 7 0 0 0 12 2z" },
  { to: "/app/customers", label: "Customers (ML)", icon: "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" },
  { to: "/app/forecast", label: "Forecast", icon: "M3 17l6-6 4 4 8-8M15 7h6v6" },
  { to: "/app/assistant", label: "AI Analyst", icon: "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z", perm: "assistant" },
  { to: "/app/reports", label: "Reports", icon: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 13h8M8 17h5", perm: "export" },
  { to: "/app/admin", label: "Admin", admin: true, icon: "M12 2l8 3v6c0 5-3.4 9.4-8 11-4.6-1.6-8-6-8-11V5zM9 12l2 2 4-4" },
  { to: "/app/team", label: "Team", account: true, icon: "M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM23 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" },
  { to: "/app/settings", label: "Settings", account: true, icon: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" },
];

function Icon({ d }: { d: string }) {
  return <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;
}

export default function Layout() {
  const { user, loading, org, can, signOut, switchOrg, isGuest, guestToken, refresh } = useAuth();
  const toast = useToast();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);       // mobile drawer
  const [collapsed, setCollapsed] = useState(false); // desktop rail
  const [menu, setMenu] = useState(false);
  const [newOrg, setNewOrg] = useState("");

  if (loading) return <Spinner label="Loading your workspace" />;
  if (!user) return <Navigate to="/login" replace />;
  if (!org) return <div className="p-6">No organization found for this account.</div>;

  const createOrg = async () => {
    if (!newOrg.trim()) return;
    try { await api("/orgs/", { body: { name: newOrg.trim() } }); toast("Organization created."); setNewOrg(""); window.location.assign("/app"); }
    catch (e: any) { toast(e.message, "err"); }
  };
  const items = NAV.filter((n) => (!n.perm || can(n.perm)) && !(isGuest && n.account) && (!n.admin || user.is_platform_admin));
  const migrate = async () => {
    try {
      const r = await api<{ moved: number }>("/guest/migrate/", { method: "POST", body: {}, headers: { "X-Guest-Token": guestToken ?? "" } });
      session.clearGuest(); toast(`${r.moved} dataset(s) moved to your account.`); window.location.assign("/app/datasets");
    } catch (e: any) { toast(e.message, "err"); if (/expired|invalid/i.test(e.message)) { session.clearGuest(); await refresh(); } }
  };

  const sidebar = (
    <nav className="flex flex-col h-full sidebar-bg text-white" aria-label="Main">
      <Link to="/app" className="flex items-center gap-2 px-4 h-16 font-semibold" onClick={() => setOpen(false)}><Logo />{!collapsed && <span>DataVista</span>}</Link>
      <ul className="flex-1 px-2 space-y-1 overflow-y-auto">
        {items.map((n) => (
          <li key={n.to}>
            <NavLink to={n.to} end={n.to === "/app"} onClick={() => setOpen(false)} title={n.label}
              className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 min-h-[42px] text-sm ${isActive ? "bg-white/15 text-white font-medium shadow-inner" : "text-indigo-100 hover:bg-white/10"}`}>
              <Icon d={n.icon} />{!collapsed && n.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <button className="hidden lg:flex items-center gap-3 px-5 min-h-[44px] text-xs text-blue-200 hover:text-white" onClick={() => setCollapsed((c) => !c)}>
        <span aria-hidden="true">{collapsed ? "»" : "«"}</span>{!collapsed && "Collapse"}
      </button>
    </nav>
  );

  return (
    <div className="h-full flex">
      <aside className={`hidden lg:block shrink-0 ${collapsed ? "w-[68px]" : "w-60"}`}>{sidebar}</aside>
      {open && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div className="w-64 max-w-[80%]">{sidebar}</div>
          <button className="flex-1 bg-black/40" aria-label="Close menu" onClick={() => setOpen(false)} />
        </div>
      )}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 shrink-0 bg-surface border-b border-surface-line flex items-center gap-3 px-4">
          <button className="lg:hidden btn-secondary !px-3" aria-label="Open menu" onClick={() => setOpen(true)}>☰</button>
          {isGuest ? <span className="text-sm font-medium">Guest workspace</span> : <div className="relative min-w-0">
            <label className="sr-only" htmlFor="org-switch">Organization</label>
            <select id="org-switch" className="input !min-h-[36px] max-w-[200px] sm:max-w-[260px] font-medium" value={org.id}
              onChange={(e) => (e.target.value === "new" ? setMenu(true) : switchOrg(Number(e.target.value)))}>
              {user.organizations.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
              <option value="new">+ New organization…</option>
            </select>
          </div>}
          {org.is_demo && <span className="hidden sm:inline text-xs rounded-full bg-amber-50 text-amber-800 px-2 py-1">Sample data workspace</span>}
          <div className="flex-1" />
          <ThemeButton />
          <span className="hidden md:inline text-xs text-ink-soft">{org.role_label}</span>
          <div className="relative">
            <button className="h-9 w-9 rounded-full bg-brand-600 text-white text-sm font-semibold" aria-haspopup="menu" aria-label="Account menu" onClick={() => setMenu((m) => !m)}>
              {isGuest ? "G" : (user.full_name || user.email)[0].toUpperCase()}
            </button>
            {menu && (
              <div role="menu" className="absolute right-0 mt-2 w-72 card p-4 z-30">
                <p className="text-sm font-medium truncate">{user.full_name || user.email}</p>
                <p className="text-xs text-ink-soft truncate">{user.email}</p>
                {!user.email_verified && <p className="text-xs text-amber-800 mt-2">Email not verified yet. Check your inbox.</p>}
                {!isGuest && <div className="mt-3 border-t border-surface-line pt-3">
                  <label className="label" htmlFor="new-org">Create another organization</label>
                  <div className="flex gap-2"><input id="new-org" className="input" value={newOrg} onChange={(e) => setNewOrg(e.target.value)} placeholder="Company name" /><button className="btn-secondary" onClick={createOrg}>Add</button></div>
                </div>}
                <button className="btn-secondary w-full mt-3" onClick={async () => { await signOut(); nav(isGuest ? "/" : "/login"); }}>{isGuest ? "End guest session" : "Sign out"}</button>
              </div>
            )}
          </div>
        </header>
        {isGuest && user.guest && (
          <div className="bg-brand-50 text-ink border-b border-surface-line px-4 py-2 text-sm flex flex-wrap items-center gap-x-4 gap-y-1" role="status">
            <span><b>Guest mode.</b> Your data is temporary and is deleted after {user.guest.limits.ttl_hours} hours (expires {new Date(user.guest.expires_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}).</span>
            <span className="text-ink-soft">Uploads {user.guest.usage.datasets}/{user.guest.limits.datasets} · AI questions {user.guest.usage.ai_questions}/{user.guest.limits.ai_questions} · Exports {user.guest.usage.exports}/{user.guest.limits.exports}</span>
            <Link to="/register" className="btn-primary !min-h-[30px] ml-auto">Create free account</Link>
          </div>
        )}
        {!isGuest && guestToken && (
          <div className="bg-amber-50 text-amber-800 border-b border-surface-line px-4 py-2 text-sm flex flex-wrap items-center gap-3" role="status">
            <span>You have data from a guest session. Move it into this account to keep it.</span>
            <button className="btn-primary !min-h-[30px]" onClick={migrate}>Move my guest data</button>
            <button className="btn-secondary !min-h-[30px]" onClick={() => { session.clearGuest(); refresh(); }}>Discard</button>
          </div>
        )}
        <main className="flex-1 overflow-y-auto" onClick={() => menu && setMenu(false)}>
          <div className="max-w-[1280px] mx-auto p-4 sm:p-6 fade-in"><Suspense fallback={<Spinner />}><Outlet /></Suspense></div>
        </main>
      </div>
    </div>
  );
}
