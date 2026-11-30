import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { UserProvider, useUser } from "./context/UserContext.jsx";
import { ThemeProvider } from "./context/ThemeContext.jsx";
import AppShell from "./layouts/AppShell.jsx";
import { NotificationProvider } from "./layouts/NotificationContext.jsx";
import AuditPage from "./pages/AuditPage.jsx";
import ChequeDetailPage from "./pages/ChequeDetailPage.jsx";
import ChequeHistoryPage from "./pages/ChequeHistoryPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import NotFoundPage from "./pages/NotFoundPage.jsx";
import PasswordChangePage from "./pages/PasswordChangePage.jsx";
import ReviewDetailPage from "./pages/ReviewDetailPage.jsx";
import ReviewQueuePage from "./pages/ReviewQueuePage.jsx";
import SystemStatusPage from "./pages/SystemStatusPage.jsx";
import UploadPage from "./pages/UploadPage.jsx";
import UserManagementPage from "./pages/UserManagementPage.jsx";
import { PERMISSION } from "./utils/constants.js";

function ForbiddenPage() { return <section className="empty-state"><h1>Access unavailable</h1><p>Your account does not have permission to view this workspace.</p></section>; }
function RequirePermission({ permission, children }) { const { hasPermission } = useUser(); return hasPermission(permission) ? children : <ForbiddenPage />; }

function RootRoutes() {
  const { profile, loading } = useUser();
  if (loading) return <div className="auth-loading" role="status">Checking your secure session…</div>;
  if (!profile) return <LoginPage />;
  if (profile.password_change_required) return <PasswordChangePage />;
  return <Routes><Route element={<AppShell />}>
    <Route path="/" element={<RequirePermission permission={PERMISSION.CHEQUE_VIEW}><DashboardPage /></RequirePermission>} />
    <Route path="/upload" element={<RequirePermission permission={PERMISSION.CHEQUE_UPLOAD}><UploadPage /></RequirePermission>} />
    <Route path="/cheques" element={<RequirePermission permission={PERMISSION.CHEQUE_VIEW}><ChequeHistoryPage /></RequirePermission>} />
    <Route path="/cheques/:chequeId" element={<RequirePermission permission={PERMISSION.CHEQUE_VIEW}><ChequeDetailPage /></RequirePermission>} />
    <Route path="/reviews" element={<RequirePermission permission={PERMISSION.REVIEW_VIEW}><ReviewQueuePage /></RequirePermission>} />
    <Route path="/reviews/:reviewCaseId" element={<RequirePermission permission={PERMISSION.REVIEW_VIEW}><ReviewDetailPage /></RequirePermission>} />
    <Route path="/audit" element={<RequirePermission permission={PERMISSION.AUDIT_VIEW}><AuditPage /></RequirePermission>} />
    <Route path="/audit/:chequeId" element={<RequirePermission permission={PERMISSION.AUDIT_VIEW}><AuditPage /></RequirePermission>} />
    <Route path="/admin/users" element={<RequirePermission permission={PERMISSION.USERS_VIEW}><UserManagementPage /></RequirePermission>} />
    <Route path="/status" element={<SystemStatusPage />} />
    <Route path="*" element={<NotFoundPage />} />
  </Route></Routes>;
}

export default function App() {
  return <BrowserRouter><NotificationProvider><ThemeProvider><UserProvider><RootRoutes /></UserProvider></ThemeProvider></NotificationProvider></BrowserRouter>;
}
