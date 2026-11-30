import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";

function mockFetch() {
  vi.stubGlobal("fetch", vi.fn((url) => {
    const path = String(url);
    if (path.includes("/auth/session")) return Promise.resolve({ ok: false, status: 401, json: () => Promise.resolve({ detail: "Authentication is required." }) });
    if (path.includes("/auth/login")) return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ user: { user_id:"1", username:"operator", roles:["OPERATOR"], permissions:["cheque.view","cheque.upload","cheque.process"], password_change_required:false } }) });
    if (path.includes("/dashboard/summary")) return Promise.resolve({ok:true,json:()=>Promise.resolve({total_cheques:0,approved:0,under_review:0,rejected:0,fraud_detected:0,average_processing_time_seconds:null,average_ocr_confidence:null})});
    if (path.includes("/dashboard/fraud-statistics")) return Promise.resolve({ok:true,json:()=>Promise.resolve({low_risk:0,medium_risk:0,high_risk:0,critical_risk:0})});
    if (path.includes("/dashboard/processing-statistics")) return Promise.resolve({ok:true,json:()=>Promise.resolve({average_processing_time:null,ocr_success_rate:null,validation_success_rate:null,manual_review_rate:null})});
    if (path.includes("/cheques?page=1&limit=5")) return Promise.resolve({ok:true,json:()=>Promise.resolve({cheques:[],total:0,page:1})});
    return Promise.reject(new Error(`Unexpected fetch to ${url}`));
  }));
}

describe("App authentication and theme", () => {
  beforeEach(() => { localStorage.clear(); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it("requires an employee login before opening the workspace", async () => {
    mockFetch(); render(<App />);
    expect(await screen.findByText("Sign in with your employee account.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/username or email/i), { target: { value:"operator" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value:"Password123456" } });
    fireEvent.click(screen.getByRole("button", { name:"Sign in" }));
    expect(await screen.findByText("Total cheques")).toBeInTheDocument();
  });

  it("persists the selected light or dark appearance preference", async () => {
    mockFetch(); const view = render(<App />);
    await screen.findByText("Sign in with your employee account.");
    fireEvent.click(screen.getByRole("button", { name:/switch to dark theme/i }));
    await waitFor(() => expect(localStorage.getItem("meridian_theme")).toBe("dark"));
    expect(document.documentElement.dataset.theme).toBe("dark");
    view.unmount(); render(<App />);
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe("dark"));
    expect(screen.getByRole("button", { name:/switch to light theme/i })).toBeInTheDocument();
  });
});
