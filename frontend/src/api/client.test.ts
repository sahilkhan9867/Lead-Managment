import { afterEach, describe, expect, it, vi } from "vitest";

import { apiRequest, ApiError, type PaginatedResponse } from "./client";

function fakeResponse(status: number, body: unknown) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  } as Response;
}

describe("shared API client", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("normalizes DRF validation errors into one message and field map", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      fakeResponse(400, { email: ["Enter a valid email address."] }),
    ));

    const error = await apiRequest("/api/leads/").catch((result: unknown) => result);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 400,
      message: "Enter a valid email address.",
      fields: { email: ["Enter a valid email address."] },
    });
  });

  it("uses the standard server error envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      fakeResponse(403, {
        error: { code: "permission_denied", message: "Access denied.", fields: {} },
      }),
    ));

    const error = await apiRequest("/api/leads/").catch((result: unknown) => result);

    expect(error).toMatchObject({ status: 403, message: "Access denied." });
  });

  it("fetches a CSRF token before state-changing requests", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(fakeResponse(200, { csrfToken: "csrf-value" }))
      .mockResolvedValueOnce(fakeResponse(204, null));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest<void>("/api/auth/session/", { method: "DELETE" });

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1][1]).toMatchObject({
      method: "DELETE",
      credentials: "include",
    });
    const headers = fetchMock.mock.calls[1][1]?.headers as Headers;
    expect(headers.get("X-CSRFToken")).toBe("csrf-value");
  });

  it("exports the standard count/next/previous/results pagination shape", () => {
    const page: PaginatedResponse<{ id: number }> = {
      count: 0,
      next: null,
      previous: null,
      results: [],
    };
    expect(page.results).toEqual([]);
    expect(page.count).toBe(0);
  });
});
