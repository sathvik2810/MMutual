import { useState } from "react";
import { changePassword } from "../api/auth.js";
import { useUser } from "../context/UserContext.jsx";

export default function PasswordChangePage() {
  const { profile, refresh, signOut } = useUser();
  const [current, setCurrent] = useState(""); const [next, setNext] = useState(""); const [confirm, setConfirm] = useState(""); const [message, setMessage] = useState(""); const [error, setError] = useState("");
  async function submit(event) { event.preventDefault(); setMessage(""); setError(""); if (next !== confirm) { setError("New passwords do not match."); return; }
    try { const result = await changePassword(current, next); setMessage(result.message); await refresh(); } catch (err) { setError(err.message); }
  }
  return <div className="app-root auth-screen"><section className="auth-brand-panel"><div className="auth-story"><h2>One more step to secure your account.</h2><p>Your administrator set a temporary password. Choose a new password to continue.</p></div></section><section className="auth-form-side"><div className="auth-card"><h1>Update your password</h1><p>{profile?.username}</p>{error && <div className="auth-note" role="alert">{error}</div>}{message && <p role="status">{message}</p>}<form className="mt-6 space-y-4" onSubmit={submit}>
    <label className="block text-xs font-semibold">Current password<input required type="password" autoComplete="current-password" value={current} onChange={(e)=>setCurrent(e.target.value)} className="mt-2 block w-full rounded-md border px-3 py-2.5 text-sm" /></label>
    <label className="block text-xs font-semibold">New password<input required minLength={12} maxLength={128} type="password" autoComplete="new-password" value={next} onChange={(e)=>setNext(e.target.value)} className="mt-2 block w-full rounded-md border px-3 py-2.5 text-sm" /><small>12–128 characters, including a letter and a number.</small></label>
    <label className="block text-xs font-semibold">Confirm new password<input required type="password" autoComplete="new-password" value={confirm} onChange={(e)=>setConfirm(e.target.value)} className="mt-2 block w-full rounded-md border px-3 py-2.5 text-sm" /></label>
    <button className="auth-submit" type="submit">Update password</button><button className="text-sm underline" type="button" onClick={signOut}>Sign out</button>
  </form></div></section></div>;
}
