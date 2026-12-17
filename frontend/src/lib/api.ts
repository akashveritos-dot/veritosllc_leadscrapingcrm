/** Error from the API: `detail` is the backend's machine-readable reason, e.g. "invalid_credentials". */
export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

// CSRF token lives in memory only: never in localStorage or a cookie we write.
let csrfToken = '';
export const setCsrfToken = (t: string) => { csrfToken = t; };

// AuthProvider registers this to react to an ended session or a forced password change.
let authErrorHandler: ((e: ApiError) => void) | null = null;
export const setAuthErrorHandler = (fn: ((e: ApiError) => void) | null) => { authErrorHandler = fn; };

const UNSAFE = new Set(['POST', 'PATCH', 'PUT', 'DELETE']);

export async function request<T>(path: string, opts: {method?: string; body?: unknown} = {}): Promise<T> {
  const method = (opts.method ?? 'GET').toUpperCase();
  const headers: Record<string, string> = {Accept: 'application/json'};
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  if (UNSAFE.has(method)) headers['X-CSRF-Token'] = csrfToken;
  const r = await fetch(path, {
    method, headers, credentials: 'same-origin',
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
  if (!r.ok) {
    let detail = `http_${r.status}`;
    try {
      const j = await r.json();
      if (typeof j?.detail === 'string') detail = j.detail;
    } catch { /* non-JSON error body */ }
    const err = new ApiError(r.status, detail);
    authErrorHandler?.(err);
    throw err;
  }
  return (r.status === 204 ? undefined : await r.json()) as T;
}

export const getJson = <T,>(path: string) => request<T>(path);

const POLICY: Record<string, string> = {
  too_short: 'Use at least 12 characters.',
  too_long: 'Use at most 256 characters.',
  same_as_email: 'The password cannot be your email address.',
  common: 'This password is too common. Choose something less predictable.',
  same_as_current: 'The new password must be different from the current one.',
};

const MESSAGES: Record<string, string> = {
  invalid_credentials: 'Email or password is incorrect.',
  too_many_attempts: 'Too many sign-in attempts. Wait 15 minutes, then try again.',
  not_authenticated: 'Your session has ended. Sign in again.',
  forbidden: "You don't have access to do this.",
  password_change_required: 'Change your password to continue.',
  email_taken: 'A user with this email already exists.',
  last_admin: 'This is the last active administrator. Make another user an administrator first.',
  not_found: 'This record does not exist. It may have been removed, or the link is wrong.',
  invalid_assignee: 'That person cannot be assigned leads. Choose an active administrator, manager or sales user.',
  cannot_modify_self: "You can't change your own role or disable your own account.",
};

/** Human message for any error thrown by `request` (or a network failure). */
export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.detail.startsWith('password_policy:')) return POLICY[e.detail.slice(16)] ?? 'This password does not meet the password policy.';
    return MESSAGES[e.detail] ?? `The server could not complete the request (HTTP ${e.status}). Try again.`;
  }
  return 'Could not reach the server. Check your connection and try again.';
}

/** Formats an ISO UTC time in the viewer's time zone and names the zone. `short` drops the year when it is the current one. */
export function formatTime(iso: string | null, short = false): string {
  if (!iso) return 'Not recorded';
  const d = new Date(iso);
  const year = short && d.getFullYear() === new Date().getFullYear() ? undefined : 'numeric';
  return new Intl.DateTimeFormat(undefined, {year, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short'}).format(d);
}

export const num = (n: number | undefined) => (n ?? 0).toLocaleString();
