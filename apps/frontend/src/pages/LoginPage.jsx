import { useState } from "react";
import { useUser } from "../context/UserContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import { Brand, Icon } from "../layouts/AppShell.jsx";

export default function LoginPage() {
  const { signIn } = useUser();
  const { theme, toggleTheme } = useTheme();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError("");
    try { await signIn(username, password); }
    catch (err) { setError(err.message || "Unable to sign in. Please try again."); }
    finally { setBusy(false); }
  }
  return <div className="app-root auth-screen">
    <section className="auth-brand-panel"><Brand /><div className="auth-story"><h2>Clarity at every step of cheque operations.</h2><p>A secure workspace for intake, verification, risk review, and the decisions that protect every transaction.</p></div><span className="auth-caption">Secure processing workspace</span></section>
    <section className="auth-form-side"><button type="button" className="icon-button auth-theme" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}><Icon name={theme === "dark" ? "sun" : "moon"} /></button>
      <div className="auth-card"><h1>Welcome to Meridian</h1><p>Sign in with your employee account.</p>
        {error && <div className="auth-note" role="alert">{error}</div>}
        <form className="mt-6 space-y-5" onSubmit={submit}>
          <div><label htmlFor="username" className="block text-xs font-semibold text-slate-700">Username or email</label><input id="username" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} className="mt-2 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm" /></div>
          <div><label htmlFor="password" className="block text-xs font-semibold text-slate-700">Password</label><input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="mt-2 block w-full rounded-md border border-slate-300 px-3 py-2.5 text-sm" /></div>
          <button type="submit" disabled={busy} className="auth-submit">{busy ? "Signing in…" : "Sign in"}</button>
        </form>
      </div>
    </section>
  </div>;
}
