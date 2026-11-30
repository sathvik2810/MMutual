import { useEffect, useState } from "react";
import { useUser } from "../context/UserContext.jsx";
import { activateEmployee, createEmployee, deactivateEmployee, listEmployees, listRoles, resetEmployeePassword, updateEmployee, updateRolePermissions } from "../api/admin.js";

export default function UserManagementPage() {
  const { userId } = useUser();
  const [users, setUsers] = useState([]); const [roles, setRoles] = useState([]); const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const [resetTarget, setResetTarget] = useState(null); const [resetValue, setResetValue] = useState("");
  const [form, setForm] = useState({ username: "", email: "", initial_password: "", roles: ["OPERATOR"] });
  const load = async () => { const [u, r] = await Promise.all([listEmployees(), listRoles()]); setUsers(u.users); setRoles(r.roles); };
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);
  async function submit(event) { event.preventDefault(); setBusy(true); setError(""); try { await createEmployee(form); setForm({username:"",email:"",initial_password:"",roles:["OPERATOR"]}); await load(); } catch (e) { setError(e.message); } finally { setBusy(false); } }
  async function toggle(user) { setError(""); try { if(user.status === "ACTIVE") await deactivateEmployee(user.user_id); else await activateEmployee(user.user_id); await load(); } catch(e) { setError(e.message); } }
  async function setUserRole(user, role) { setError(""); try { await updateEmployee(user.user_id, { roles: [role] }); await load(); } catch(e) { setError(e.message); } }
  async function resetPassword(event) { event.preventDefault(); if (!resetTarget) return; setError(""); try { await resetEmployeePassword(resetTarget.user_id, resetValue); setResetTarget(null); setResetValue(""); await load(); } catch(e) { setError(e.message); } }
  async function setPermissions(role, permissions) { setError(""); try { await updateRolePermissions(role.name, permissions); await load(); } catch(e) { setError(e.message); } }
  const allPermissions = ["audit.view","cheque.approve","cheque.process","cheque.reject","cheque.review","cheque.upload","cheque.view","permissions.manage","roles.assign","system.configure","users.create","users.deactivate","users.update","users.view"];
  return <section className="page-section">
    <div className="page-heading"><div><p className="eyebrow">ACCESS CONTROL</p><h1>Employee access</h1><p className="page-description">Manage employee accounts, role assignments, and permission sets.</p></div></div>
    {error && <div className="auth-note" role="alert">{error}</div>}
    <div className="content-card"><div className="section-heading"><div><h2>Create employee</h2><p>New accounts must change this initial password at first sign in.</p></div></div>
      <form onSubmit={submit} className="employee-create-form">
        <label>Username<input required minLength={3} value={form.username} onChange={(e)=>setForm({...form,username:e.target.value})} /></label>
        <label>Email<input required type="email" value={form.email} onChange={(e)=>setForm({...form,email:e.target.value})} /></label>
        <label>Initial password<input required minLength={12} type="password" value={form.initial_password} onChange={(e)=>setForm({...form,initial_password:e.target.value})} /></label>
        <label>Role<select value={form.roles[0]} onChange={(e)=>setForm({...form,roles:[e.target.value]})}>{roles.filter(r=>r.name!=="SYSTEM_SERVICE").map(r=><option key={r.name} value={r.name}>{r.label}</option>)}</select></label>
        <button className="primary-button" disabled={busy}>{busy ? "Creating…" : "Create employee"}</button>
      </form>
    </div>
    <div className="content-card"><div className="section-heading"><div><h2>Employee directory</h2><p>{users.length} accounts</p></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Employee</th><th>Email</th><th>Role</th><th>Status</th><th>First sign-in</th><th>Action</th></tr></thead><tbody>
      {users.map((user)=><tr key={user.user_id}><td><strong>{user.username}</strong><small>{user.user_id}</small></td><td>{user.email}</td><td><select aria-label={`Role for ${user.username}`} value={user.roles[0]} disabled={user.user_id === userId} onChange={(e)=>setUserRole(user,e.target.value)}>{roles.filter(r=>r.name!=="SYSTEM_SERVICE").map(r=><option key={r.name}>{r.name}</option>)}</select></td><td><span className={`status-pill ${user.status === "ACTIVE" ? "status-active" : "status-inactive"}`}>{user.status}</span></td><td>{user.password_change_required ? "Required" : "Complete"}</td><td><button className="text-button" disabled={user.user_id === userId} onClick={()=>setResetTarget(user)}>Reset password</button><button className="text-button ml-3" disabled={user.user_id === userId} onClick={()=>toggle(user)}>{user.status === "ACTIVE" ? "Deactivate" : "Activate"}</button></td></tr>)}
      {!users.length && <tr><td colSpan="6">No employee accounts found.</td></tr>}</tbody></table></div>
    </div>
    {resetTarget && <div className="modal-backdrop"><section className="auth-card reset-dialog" role="dialog" aria-modal="true" aria-labelledby="reset-title"><h2 id="reset-title">Reset {resetTarget.username}’s password</h2><p>Set a temporary password and share it through your approved secure channel. The employee must replace it at next sign-in.</p>{error && <div className="auth-note" role="alert">{error}</div>}<form onSubmit={resetPassword}><label className="block text-xs font-semibold">Temporary password<input required minLength={12} maxLength={128} autoComplete="new-password" type="password" value={resetValue} onChange={(e)=>setResetValue(e.target.value)} className="mt-2 block w-full rounded-md border px-3 py-2.5 text-sm" /></label><div className="dialog-actions"><button className="text-button" type="button" onClick={()=>{setResetTarget(null);setResetValue("");}}>Cancel</button><button className="primary-button" type="submit">Reset password</button></div></form></section></div>}
    <div className="content-card"><div className="section-heading"><div><h2>Role permissions</h2><p>Permission changes take effect on the next request.</p></div></div>
      {roles.map(role=><details key={role.name} className="role-permission"><summary>{role.label}<small>{role.description}</small></summary><div className="permission-grid">{allPermissions.map(permission=>{ const reviewOnly=["cheque.review","cheque.approve","cheque.reject"].includes(permission); const adminOnly=["users.view","users.create","users.update","users.deactivate","roles.assign","permissions.manage","system.configure"].includes(permission); const locked=(reviewOnly&&role.name!=="REVIEWER")||(adminOnly&&role.name!=="ADMINISTRATOR")||(role.name==="ADMINISTRATOR"&&["users.view","users.create","users.update","users.deactivate","roles.assign","permissions.manage"].includes(permission))||(role.name==="AUDITOR"&&["cheque.upload","cheque.process","cheque.review","cheque.approve","cheque.reject","users.create","users.update","users.deactivate","roles.assign","permissions.manage","system.configure"].includes(permission))||(role.name==="SYSTEM_SERVICE"&&!(["cheque.process","cheque.view"].includes(permission))); return <label key={permission}><input type="checkbox" checked={role.permissions.includes(permission)} disabled={locked} onChange={(e)=>setPermissions(role, e.target.checked ? [...role.permissions,permission] : role.permissions.filter(p=>p!==permission))} />{permission}</label>; })}</div></details>)}
    </div>
  </section>;
}
