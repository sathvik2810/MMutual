import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useUser } from "../context/UserContext.jsx";
import { useTheme } from "../context/ThemeContext.jsx";
import { PERMISSION, ROLE_LABELS } from "../utils/constants.js";
import { useNotifications } from "./NotificationContext.jsx";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", end: true, permission: PERMISSION.CHEQUE_VIEW, icon: "grid" },
  { to: "/upload", label: "New deposit", permission: PERMISSION.CHEQUE_UPLOAD, icon: "upload" },
  { to: "/cheques", label: "Cheque records", permission: PERMISSION.CHEQUE_VIEW, icon: "file" },
  { to: "/reviews", label: "Review queue", permission: PERMISSION.REVIEW_VIEW, icon: "inbox" },
  { to: "/audit", label: "Audit trail", permission: PERMISSION.AUDIT_VIEW, icon: "pulse" },
  { to: "/admin/users", label: "Employee access", permission: PERMISSION.USERS_VIEW, icon: "status" },
  { to: "/status", label: "System status", permission: null, icon: "status" },
];

function Icon({ name, size = 18 }) {
  const common = { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
  const shapes = {
    grid: <><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></>,
    upload: <><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5"/><path d="M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/></>,
    file: <><path d="M13 3.5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10z"/><path d="M13 3.5V10h7M8 14h8M8 17.5h8"/></>,
    inbox: <><path d="M4 4.5h16l1 10v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4z"/><path d="M3.5 14h5l1.5 2h4l1.5-2h5"/></>,
    pulse: <><path d="M3 12h4l2.2-6 4 12 2.2-6H21"/></>,
    status: <><circle cx="12" cy="12" r="8.5"/><path d="m8.5 12 2.3 2.3 4.8-5"/></>,
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2.5v2m0 15v2m9.5-9.5h-2m-15 0h-2m16.2-6.2-1.4 1.4M6.7 17.3l-1.4 1.4m13.4 0-1.4-1.4M6.7 6.7 5.3 5.3"/></>,
    moon: <path d="M20.5 15.2A8.6 8.6 0 0 1 8.8 3.5 8.7 8.7 0 1 0 20.5 15.2Z"/>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
    collapse: <><path d="M14.5 5 7.5 12l7 7"/><path d="M20 5v14"/></>,
    expand: <><path d="m9.5 5 7 7-7 7"/><path d="M4 5v14"/></>,
    chevron: <path d="m7 10 5 5 5-5"/>,
  };
  return <svg {...common}>{shapes[name] || shapes.grid}</svg>;
}

function Brand({ compact = false }) {
  return <div className={`brand-lockup ${compact ? "brand-compact" : ""}`}>
    <span className="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><path d="M16 2.8 27 7v8.2c0 7-4.7 11.8-11 14-6.3-2.2-11-7-11-14V7l11-4.2Z" fill="currentColor"/><path d="m10.2 15.8 3.7 3.6 7.8-8" stroke="var(--brand-check)" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"/></svg></span>
    {!compact && <span className="brand-copy"><strong>Meridian</strong><small>CHEQUE OPERATIONS</small></span>}
  </div>;
}

function NotificationTray() {
  const { notifications, dismiss } = useNotifications();
  if (!notifications.length) return null;
  return <div className="notification-tray" data-testid="notification-tray" aria-live="polite">
    {notifications.map((n) => <div key={n.id} className={`notification notification-${n.type || "info"}`}>
      <span>{n.message}</span><button type="button" onClick={() => dismiss(n.id)} aria-label="Dismiss notification">×</button>
    </div>)}
  </div>;
}

function pageTitle(path) {
  if (path.startsWith("/reviews/")) return "Review case";
  if (path.startsWith("/cheques/")) return "Cheque details";
  if (path.startsWith("/audit/")) return "Audit trail";
  return NAV_ITEMS.find((item) => item.to === path)?.label || "Operations";
}

export default function AppShell() {
  const { profile, signOut, hasPermission } = useUser();
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem("meridian_sidebar") === "collapsed"; } catch { return false; }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();
  const { notify } = useNotifications();

  async function handleSignOut() {
    try { await signOut(); }
    catch (error) { notify(error?.message || "Could not reach the authentication service. Your local workspace was closed.", "error"); }
  }

  function toggleSidebar() {
    setCollapsed((value) => {
      try { localStorage.setItem("meridian_sidebar", value ? "expanded" : "collapsed"); } catch { /* session-only collapse */ }
      return !value;
    });
  }

  const nav = <>
    <div className="sidebar-brand"><Brand /><span className="environment-tag">OPERATIONS</span></div>
    <div className="nav-caption">WORKSPACE</div>
    <nav className="primary-nav" aria-label="Primary navigation">
      {NAV_ITEMS.filter((item) => !item.permission || hasPermission(item.permission)).map((item) => (
        <NavLink key={item.to} to={item.to} end={item.end} title={collapsed ? item.label : undefined}
          onClick={() => setMobileOpen(false)} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
          <Icon name={item.icon} /><span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
    <div className="sidebar-bottom">
      <div className="secure-note"><span className="secure-dot" />{!collapsed && <span>Connected to workspace</span>}</div>
      <button className="collapse-control" type="button" onClick={toggleSidebar} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
        <Icon name={collapsed ? "expand" : "collapse"} /><span>{!collapsed && "Collapse menu"}</span>
      </button>
    </div>
  </>;

  return <div className={`app-root ${collapsed ? "sidebar-collapsed" : ""}`}>
    <NotificationTray />
    <aside className="desktop-sidebar">{nav}</aside>
    {mobileOpen && <><button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} /><aside className="mobile-sidebar">{nav}</aside></>}
    <div className="app-main">
      <header className="topbar">
        <div className="topbar-leading">
          <button className="icon-button mobile-menu" type="button" aria-label="Open navigation" onClick={() => setMobileOpen(true)}><Icon name="menu" /></button>
          <div className="breadcrumbs"><span>Meridian</span><b>/</b><strong>{pageTitle(location.pathname)}</strong></div>
        </div>
        <div className="topbar-actions">
          <span className="live-indicator"><i /> API workspace</span>
          <button className="icon-button theme-toggle" type="button" onClick={toggleTheme} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}><Icon name={theme === "dark" ? "sun" : "moon"} /></button>
          <div className="user-menu"><span className="avatar">{(profile?.username || "U").slice(0, 1).toUpperCase()}</span><span className="user-meta"><strong>{profile?.username ?? "Workspace user"}</strong><small>{(profile?.roles || []).map((name) => ROLE_LABELS[name] ?? name).join(", ")}</small></span><Icon name="chevron" size={15} /></div>
          <button type="button" onClick={handleSignOut} className="switch-role">Sign out</button>
        </div>
      </header>
      <main className="page-content"><Outlet /></main>
      <footer className="app-footer"><span>Meridian Cheque Operations</span><span>Internal workspace · Development mode</span></footer>
    </div>
  </div>;
}

export { NAV_ITEMS, Brand, Icon };
