import { request } from "./client.js";

export const login = (username, password) => request("/auth/login", { method: "POST", body: { username, password } });
export const getSession = () => request("/auth/session");
export const logout = () => request("/auth/logout", { method: "POST", body: {} });
export const changePassword = (current_password, new_password) => request("/auth/change-password", { method: "POST", body: { current_password, new_password } });
