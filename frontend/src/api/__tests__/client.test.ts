import { afterEach, describe, expect, it, vi } from "vitest";
import { createApiClient, resolveBaseUrl } from "../client";

describe("resolveBaseUrl & createApiClient", () => {
  const originalEnv = { ...import.meta.env };
  const originalLocation = window.location;

  afterEach(() => {
    vi.unstubAllEnvs();
    Object.keys(import.meta.env).forEach((key) => {
      if (!(key in originalEnv)) {
        delete (import.meta.env as Record<string, unknown>)[key];
      }
    });
    Object.assign(import.meta.env, originalEnv);
    Object.defineProperty(window, "location", {
      configurable: true,
      writable: true,
      value: originalLocation,
    });
  });

  it("prefers explicit baseUrl (including empty string for same-origin) over env and defaults", () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://127.0.0.1:9000/");

    expect(resolveBaseUrl("http://localhost:8080/")).toBe("http://localhost:8080");
    expect(resolveBaseUrl("")).toBe("");
    expect(createApiClient("http://localhost:8080/").baseUrl).toBe(
      "http://localhost:8080",
    );
  });

  it("uses non-empty VITE_API_BASE_URL when baseUrl is omitted, and strips trailing slashes", () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://127.0.0.1:9100///");
    expect(resolveBaseUrl()).toBe("http://127.0.0.1:9100");
    expect(createApiClient().baseUrl).toBe("http://127.0.0.1:9100");
  });

  it("ignores empty/whitespace VITE_API_BASE_URL and falls back to 127.0.0.1:8000 in test/dev mode", () => {
    vi.stubEnv("VITE_API_BASE_URL", "   ");
    expect(resolveBaseUrl()).toBe("http://127.0.0.1:8000");

    // Simulate Vite dev server (DEV=true, MODE='development')
    Object.assign(import.meta.env, { DEV: true, MODE: "development" });
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { protocol: "http:" },
    });
    expect(resolveBaseUrl()).toBe("http://127.0.0.1:8000");
  });

  it("returns empty string for same-origin /api/... in production browser bundles (http/https)", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    Object.assign(import.meta.env, { DEV: false, MODE: "production" });
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { protocol: "http:" },
    });

    expect(resolveBaseUrl()).toBe("");

    const mockFetch = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ status: "ok", dbReachable: true, schemaVersion: 1 }),
        { status: 200 },
      ),
    );
    const client = createApiClient(undefined, mockFetch as unknown as typeof fetch);
    expect(client.baseUrl).toBe("");
    await client.getHealth();
    expect(mockFetch).toHaveBeenCalledWith(
      "/api/health",
      expect.objectContaining({ method: "GET" }),
    );

    // Also works under https:
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { protocol: "https:" },
    });
    expect(resolveBaseUrl()).toBe("");
  });

  it("falls back to http://127.0.0.1:8000 in production mode when protocol is non-HTTP (e.g. file:)", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    Object.assign(import.meta.env, { DEV: false, MODE: "production" });
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { protocol: "file:" },
    });

    expect(resolveBaseUrl()).toBe("http://127.0.0.1:8000");
  });
});
