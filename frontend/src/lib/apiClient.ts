// Thin fetch wrapper: attaches the bearer token, and is the single place
// that reacts to a 401 by clearing auth and redirecting to /login (spec 006).

// Same-origin by default: in production the backend serves this app, and in
// development Vite proxies the API paths to it (ADR-0006). The env var stays
// as an escape hatch for pointing a local frontend at a remote API.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";
const TOKEN_KEY = "patentflow_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export function apiBaseUrl(): string {
  return API_BASE_URL;
}

/** Carries the parsed `detail` from a FastAPI HTTPException, so a form can
 * show the server's message ("E-posta veya şifre hatalı.") instead of a
 * generic "request failed" string. Only thrown by `postNoRedirect` — the
 * default `request` redirects on 401 and throws a plain Error. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(detail);
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body !== undefined && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    clearToken();
    if (window.location.pathname !== "/app/login") {
      window.location.href = "/app/login";
    }
    throw new Error("Unauthorized");
  }

  if (!response.ok) {
    const body = await response.text().catch(() => "");
    throw new Error(
      `Request to ${path} failed with ${response.status}: ${body}`,
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

/** Like `post`, but does NOT redirect to /login on 401. Used by the
 * change-password form (spec 012): a 401 there means "wrong current password,"
 * not "session expired," so logging the user out is wrong. Parses the
 * FastAPI `{"detail": "..."}` body into an `ApiError` the form can display. */
async function postNoRedirect<T>(path: string, body?: unknown): Promise<T> {
  const token = getToken();
  const headers = new Headers();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  headers.set("Content-Type", "application/json");

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(body ?? {}),
  });

  if (response.ok) {
    if (response.status === 204) {
      return undefined as T;
    }
    return (await response.json()) as T;
  }

  const errorBody = await response.json().catch(() => ({}));
  throw new ApiError(response.status, errorBody.detail ?? "İstek başarısız.");
}

export const apiClient = {
  get: <T>(path: string): Promise<T> => request<T>(path),
  post: <T>(path: string, body?: unknown): Promise<T> =>
    request<T>(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body ?? {}),
    }),
  postNoRedirect: <T>(path: string, body?: unknown): Promise<T> =>
    postNoRedirect<T>(path, body),
  put: <T>(path: string, body?: unknown): Promise<T> =>
    request<T>(path, { method: "PUT", body: JSON.stringify(body ?? {}) }),
  patch: <T>(path: string, body?: unknown): Promise<T> =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body ?? {}) }),
  delete: <T>(path: string): Promise<T> =>
    request<T>(path, { method: "DELETE" }),
};
