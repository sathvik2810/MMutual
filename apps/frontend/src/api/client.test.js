import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, NetworkError, request } from "./client.js";

describe("request()", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses cookie credentials without trusting role or user ID headers", async () => {
    const fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/reviews");

    const [, init] = fetchMock.mock.calls[0];
    expect(init.credentials).toBe("include");
    expect(init.headers["X-User-Role"]).toBeUndefined();
    expect(init.headers["X-User-Id"]).toBeUndefined();
  });

  it("sends the readable CSRF cookie on state-changing requests", async () => {
    document.cookie = "meridian_csrf=csrf-token";
    const fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ ok: true }) }));
    vi.stubGlobal("fetch", fetchMock);
    await request("/reviews", { method: "POST", body: {} });
    expect(fetchMock.mock.calls[0][1].headers["X-CSRF-Token"]).toBe("csrf-token");
  });

  it("parses the documented {error:{code,message,request_id}} envelope into an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve({
          ok: false,
          status: 404,
          json: () =>
            Promise.resolve({ error: { code: "CHEQUE_NOT_FOUND", message: "The requested cheque does not exist.", request_id: "REQ-1" } }),
        }),
      ),
    );

    await expect(request("/cheques/CHK-DOES-NOT-EXIST")).rejects.toMatchObject({
      name: "ApiError", status: 404, code: "CHEQUE_NOT_FOUND", requestId: "REQ-1",
    });
  });

  it("raises a NetworkError (not a silent success) when fetch itself fails", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(request("/health")).rejects.toBeInstanceOf(NetworkError);
  });

  it("does not report a cancelled request as a backend outage", async () => {
    const cancelled = new DOMException("Request was cancelled", "AbortError");
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(cancelled)));
    await expect(request("/health")).rejects.toBe(cancelled);
  });

  it("drops empty query parameters instead of sending them as literal empty strings", async () => {
    const fetchMock = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({}) }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/cheques", { query: { status: "", risk_level: "HIGH" } });

    const [url] = fetchMock.mock.calls[0];
    expect(url).toContain("risk_level=HIGH");
    expect(url).not.toContain("status=");
  });
});

describe("ApiError", () => {
  it("carries status/code/requestId for callers to branch on", () => {
    const err = new ApiError("nope", { status: 403, code: "FORBIDDEN", requestId: "REQ-9" });
    expect(err.status).toBe(403);
    expect(err.code).toBe("FORBIDDEN");
    expect(err.requestId).toBe("REQ-9");
  });
});
