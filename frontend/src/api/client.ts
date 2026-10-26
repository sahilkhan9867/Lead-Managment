export type PaginatedResponse<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export type ApiErrorFields = Record<string, string[]>;

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly fields: ApiErrorFields = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ErrorPayload = {
  detail?: unknown;
  error?: { message?: unknown; fields?: unknown };
  [key: string]: unknown;
};

function messageFor(payload: ErrorPayload | null, status: number): string {
  const value = payload?.error?.message ?? payload?.detail;
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(String).join(" ");
  const errorFields = value && typeof value === "object" ? value : payload;
  if (errorFields && typeof errorFields === "object") {
    const messages = Object.entries(errorFields)
      .filter(([key]) => key !== "error" && key !== "detail")
      .flatMap(([, entry]) =>
      Array.isArray(entry) ? entry.map(String) : [String(entry)],
    );
    if (messages.length) return messages.join(" ");
  }
  return status >= 500 ? "The server could not complete the request." : "The request could not be completed.";
}

function fieldsFor(payload: ErrorPayload | null): ApiErrorFields {
  const source = payload?.error?.fields;
  if (source && typeof source === "object" && !Array.isArray(source)) {
    return Object.fromEntries(
      Object.entries(source).map(([key, value]) => [
        key,
        Array.isArray(value) ? value.map(String) : [String(value)],
      ]),
    );
  }

  if (!payload || payload.detail !== undefined) return {};
  return Object.fromEntries(
    Object.entries(payload).map(([key, value]) => [
      key,
      Array.isArray(value) ? value.map(String) : [String(value)],
    ]),
  );
}

async function csrfToken(): Promise<string> {
  const response = await fetch("/api/auth/csrf/", { credentials: "include" });
  if (!response.ok) throw new ApiError("Could not start a secure session. Try again.", response.status);
  const body = (await response.json()) as { csrfToken: string };
  return body.csrfToken;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers = new Headers(options.headers);
  if (typeof options.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRFToken", await csrfToken());
  }

  const response = await fetch(path, { ...options, method, headers, credentials: "include" });
  if (response.status === 204) return undefined as T;

  const payload = (await response.json().catch(() => null)) as ErrorPayload | null;
  if (!response.ok) {
    throw new ApiError(messageFor(payload, response.status), response.status, fieldsFor(payload));
  }
  return payload as T;
}
