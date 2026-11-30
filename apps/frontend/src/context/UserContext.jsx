import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { getSession, login as authenticate, logout as endSession } from "../api/auth.js";

const UserContext = createContext(null);

export function UserProvider({ children }) {
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try { const session = await getSession(); setProfile(session.user); }
    catch { setProfile(null); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => {
    refresh();
    const expire = () => { setProfile(null); setLoading(false); };
    window.addEventListener("meridian:session-expired", expire);
    return () => window.removeEventListener("meridian:session-expired", expire);
  }, [refresh]);

  const signIn = useCallback(async (username, password) => {
    const session = await authenticate(username, password);
    setProfile(session.user);
    return session.user;
  }, []);
  const signOut = useCallback(async () => {
    try { if (profile) await endSession(); } finally { setProfile(null); }
  }, [profile]);
  const hasPermission = useCallback((permission) => Boolean(profile?.permissions?.includes(permission)), [profile]);
  const value = useMemo(() => ({
    profile, userId: profile?.user_id ?? null, role: profile?.roles?.[0] ?? null,
    loading, signIn, signOut, refresh, hasPermission,
  }), [profile, loading, signIn, signOut, refresh, hasPermission]);

  return <UserContext.Provider value={value}>{children}</UserContext.Provider>;
}

export function useUser() {
  const ctx = useContext(UserContext);
  if (!ctx) throw new Error("useUser must be used within a UserProvider");
  return ctx;
}
