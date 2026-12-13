import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Card, Empty, ErrorBox, fmtDate, PageHeader, Spinner, useLoad, useToast } from "../ui";

type Log = { id: number; action: string; target: string; user: string | null; ip: string | null; created_at: string };

export default function Settings() {
  const { user, org, can, refresh } = useAuth();
  const toast = useToast();
  const [name, setName] = useState(user?.full_name ?? "");
  const audit = useLoad<Log[]>(can("audit") ? "/audit/" : null);

  const save = async () => {
    try { await api("/auth/me/", { method: "PATCH", body: { full_name: name } }); await refresh(); toast("Profile saved."); }
    catch (e: any) { toast(e.message, "err"); }
  };
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 lg:grid-cols-2 mb-4">
        <Card title="Profile">
          <label className="label" htmlFor="pf-name">Full name</label>
          <input id="pf-name" className="input" value={name} onChange={(e) => setName(e.target.value)} />
          <label className="label mt-3" htmlFor="pf-email">Email</label>
          <input id="pf-email" className="input" value={user?.email} readOnly />
          <p className="text-xs text-ink-faint mt-1">{user?.email_verified ? "Email verified." : "Email not verified yet."}</p>
          <button className="btn-primary mt-4" onClick={save}>Save profile</button>
        </Card>
        <Card title="Organization">
          <dl className="text-sm grid grid-cols-[110px_1fr] gap-y-2">
            <dt className="text-ink-soft">Name</dt><dd>{org?.name}</dd>
            <dt className="text-ink-soft">Your role</dt><dd>{org?.role_label}</dd>
            <dt className="text-ink-soft">Plan</dt><dd className="capitalize">{org?.plan}</dd>
            <dt className="text-ink-soft">Workspace</dt><dd>{org?.is_demo ? "Demo (sample data)" : "Live"}</dd>
          </dl>
          <p className="text-xs text-ink-faint mt-4">Plan changes and billing are not enabled in this build. The payment gateway is intentionally left unconfigured, so no payment is ever simulated.</p>
        </Card>
      </div>
      {can("audit") && (
        <Card title="Audit log">
          {audit.loading && <Spinner />}
          {audit.error && <ErrorBox message={audit.error} onRetry={audit.reload} />}
          {audit.data && (audit.data.length === 0 ? <Empty title="No activity yet" /> : (
            <div className="overflow-x-auto max-h-[28rem]"><table className="w-full"><thead><tr><th className="th">When</th><th className="th">Who</th><th className="th">Action</th><th className="th">Target</th><th className="th">IP</th></tr></thead>
              <tbody>{audit.data.map((l) => <tr key={l.id}><td className="td">{fmtDate(l.created_at)}</td><td className="td">{l.user ?? "–"}</td><td className="td">{l.action}</td><td className="td">{l.target}</td><td className="td">{l.ip ?? "–"}</td></tr>)}</tbody></table></div>
          ))}
        </Card>
      )}
    </>
  );
}
