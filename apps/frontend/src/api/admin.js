import { request } from "./client.js";

export const listEmployees = () => request("/admin/users");
export const listRoles = () => request("/admin/roles");
export const createEmployee = (body) => request("/admin/users", { method: "POST", body });
export const updateEmployee = (id, body) => request(`/admin/users/${encodeURIComponent(id)}`, { method: "PATCH", body });
export const activateEmployee = (id) => request(`/admin/users/${encodeURIComponent(id)}/activate`, { method: "POST", body: {} });
export const deactivateEmployee = (id) => request(`/admin/users/${encodeURIComponent(id)}/deactivate`, { method: "POST", body: {} });
export const resetEmployeePassword = (id, initial_password) => request(`/admin/users/${encodeURIComponent(id)}/reset-password`, { method: "POST", body: { initial_password } });
export const updateRolePermissions = (name, permissions) => request(`/admin/roles/${encodeURIComponent(name)}/permissions`, { method: "PUT", body: { permissions } });
