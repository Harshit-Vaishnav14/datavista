import { FormEvent, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Card, ErrorBox, fmtDate, PageHeader, Spinner, useLoad, useToast } from "../ui";

type M = { members: { id: number; email: string; full_name: string; role: string; role_label: string; joined: string }[]; invitations: { id: number; email: string; role: string; created_at: string }[]; roles: { key: string; label: string }[] };

export default function Team() {
  const { can, user } = useAuth();
  const toast = useToast();
  const { data, error, loading, reload } = useLoad<M>("/orgs/members/");
  const [email, setEmail] = useState(""); const [role, setRole] = useState("viewer"); const [busy, setBusy] = useState(false);

  const invite = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true);
    try { await api("/orgs/invitations/", { body: { email, role } }); toast(`Invitation sent to ${email}.`); setEmail(""); reload(); }
    catch (x: any) { toast(x.message, "err"); } finally { setBusy(false); }
  };
  const change = async (id: number, r: string) => { try { await api(`/orgs/members/${id}/`, { method: "PATCH", body: { role: r } }); toast("Role updated."); reload(); } catch (x: any) { toast(x.message, "err"); reload(); } };
  const remove = async (id: number, who: string) => { try { await api(`/orgs/members/${id}/`, { method: "DELETE" }); toast(`${who} removed.`); reload(); } catch (x: any) { toast(x.message, "err"); } };

  if (loading && !data) return <Spinner />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const manage = can("manage_members");
  return (
    <>
      <PageHeader title="Team" sub="Invite colleagues and choose what each person can do." />
      {can("invite") && (
        <Card title="Invite someone" className="mb-4">
          <form onSubmit={invite} className="flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[220px]"><label className="label" htmlFor="inv-email">Email</label><input id="inv-email" type="email" required className="input" value={email} onChange={(e) => setEmail(e.target.value)} /></div>
            <div><label className="label" htmlFor="inv-role">Role</label><select id="inv-role" className="input" value={role} onChange={(e) => setRole(e.target.value)}>{data!.roles.filter((r) => manage || r.key !== "owner").map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select></div>
            <button className="btn-primary" disabled={busy}>{busy ? "Sending…" : "Send invitation"}</button>
          </form>
        </Card>
      )}
      <Card title="Members" className="mb-4">
        <div className="overflow-x-auto"><table className="w-full"><thead><tr><th className="th">Person</th><th className="th">Role</th><th className="th">Joined</th><th className="th" /></tr></thead>
          <tbody>{data!.members.map((m) => (
            <tr key={m.id}><td className="td"><div className="font-medium">{m.full_name || m.email}</div><div className="text-xs text-ink-faint">{m.email}</div></td>
              <td className="td">{manage ? <select aria-label={`Role for ${m.email}`} className="input !min-h-[34px]" value={m.role} onChange={(e) => change(m.id, e.target.value)}>{data!.roles.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}</select> : <Badge tone="blue">{m.role_label}</Badge>}</td>
              <td className="td">{fmtDate(m.joined)}</td>
              <td className="td text-right">{manage && m.email !== user?.email && <button className="btn-danger !min-h-[32px]" onClick={() => remove(m.id, m.email)}>Remove</button>}</td></tr>))}</tbody></table></div>
      </Card>
      {data!.invitations.length > 0 && (
        <Card title="Pending invitations"><ul className="text-sm divide-y divide-surface-line">{data!.invitations.map((i) => <li key={i.id} className="py-2 flex flex-wrap gap-2"><span className="font-medium">{i.email}</span><Badge tone="gray">{i.role}</Badge><span className="ml-auto text-xs text-ink-faint">{fmtDate(i.created_at)}</span></li>)}</ul></Card>
      )}
      <Card title="What each role can do" className="mt-4">
        <ul className="text-sm text-ink-soft space-y-1">
          <li><b>Company Owner:</b> everything, including members and the audit log.</li>
          <li><b>Manager:</b> upload, clean, delete data, export, invite people.</li>
          <li><b>Data Analyst:</b> upload and clean data, use the AI analyst, export.</li>
          <li><b>Employee:</b> view analytics and use the AI analyst.</li>
          <li><b>Viewer:</b> view dashboards and analytics only.</li>
        </ul>
      </Card>
    </>
  );
}
