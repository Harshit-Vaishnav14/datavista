import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from "react";
import { api, session } from "./api";
import type { OrgInfo, User } from "./types";

type Ctx = {
  user: User | null;
  loading: boolean;
  org: OrgInfo | null;
  can: (perm: string) => boolean;
  signIn: (token: string, user: User) => void;
  signOut: () => Promise<void>;
  refresh: () => Promise<void>;
  switchOrg: (id: number) => void;
  startGuest: () => Promise<void>;
  guestToken: string | null;
  isGuest: boolean;
};
const AuthCtx = createContext<Ctx>(null as unknown as Ctx);
export const useAuth = () => useContext(AuthCtx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(!!session.token() || !!session.guest());

  const refresh = useCallback(async () => {
    try { setUser(await api<User>("/auth/me/")); } catch { setUser(null); }
  }, []);

  useEffect(() => {
    if (session.token() || session.guest()) refresh().finally(() => setLoading(false));
    const out = () => setUser(null);
    window.addEventListener("dv-logout", out);
    return () => window.removeEventListener("dv-logout", out);
  }, [refresh]);

  const org = useMemo(() => {
    if (!user) return null;
    if (user.is_guest) return user.organizations[0] ?? null;
    const saved = Number(session.org());
    return user.organizations.find((o) => o.id === saved) ?? user.organizations[0] ?? null;
  }, [user]);

  useEffect(() => { if (org && user && !user.is_guest) session.setOrg(org.id); }, [org, user]);

  const value: Ctx = {
    user, loading, org,
    isGuest: !!user?.is_guest,
    guestToken: session.guest(),
    startGuest: async () => {
      const r = await api<{ token: string }>("/guest/start/", { method: "POST", body: {} });
      session.clear(); session.setGuest(r.token);
      await refresh();
    },
    can: (perm) => !!org?.permissions.includes(perm),
    signIn: (token, u) => { session.setToken(token); if (u.organizations[0]) session.setOrg(u.organizations[0].id); setUser(u); },
    signOut: async () => {
      if (user?.is_guest) { try { await api("/guest/session/", { method: "DELETE" }); } catch { /* already gone */ } session.clearGuest(); setUser(null); return; }
      try { await api("/auth/logout/", { method: "POST", body: {} }); } catch { /* already signed out */ }
      session.clear(); setUser(null);
    },
    refresh,
    switchOrg: (id) => { session.setOrg(id); setUser((u) => (u ? { ...u } : u)); window.location.assign("/app"); },
  };
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
