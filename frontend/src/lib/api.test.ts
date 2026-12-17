import {afterEach, describe, expect, it, vi} from 'vitest';
import {ApiError, errorMessage, formatTime, num, request, setAuthErrorHandler, setCsrfToken} from './api';

describe('formatters', () => {
  it('names the time zone and handles missing times', () => {
    expect(formatTime(null)).toBe('Not recorded');
    expect(formatTime('2026-12-17T15:29:00Z')).toMatch(/2026/);
    expect(formatTime('2026-12-17T15:29:00Z')).toMatch(/[A-Z]{2,}|GMT/);
  });
  it('formats counts', () => expect(num(1633)).toBe((1633).toLocaleString()));
});

describe('request', () => {
  afterEach(() => { vi.unstubAllGlobals(); setCsrfToken(''); setAuthErrorHandler(null); });
  const stub = (status = 200, body: unknown = {}) => {
    const f = vi.fn(async () => new Response(status === 204 ? null : JSON.stringify(body), {status}));
    vi.stubGlobal('fetch', f);
    return f;
  };
  const headersOf = (f: ReturnType<typeof stub>) => (f.mock.calls[0] as unknown as [string, RequestInit])[1].headers as Record<string, string>;

  it('sends X-CSRF-Token on unsafe methods', async () => {
    setCsrfToken('tok-123');
    for (const method of ['POST', 'PATCH', 'PUT', 'DELETE']) {
      const f = stub(204);
      await request('/api/x', {method, body: method === 'DELETE' ? undefined : {a: 1}});
      expect(headersOf(f)['X-CSRF-Token']).toBe('tok-123');
      const init = (f.mock.calls[0] as unknown as [string, RequestInit])[1];
      expect(init.credentials).toBe('same-origin');
    }
  });

  it('does not send the CSRF token on GET', async () => {
    setCsrfToken('tok-123');
    const f = stub(200, {ok: true});
    expect(await request('/api/x')).toEqual({ok: true});
    expect(headersOf(f)['X-CSRF-Token']).toBeUndefined();
  });

  it('throws ApiError with the backend detail and tells the auth handler', async () => {
    const seen: ApiError[] = [];
    setAuthErrorHandler(e => seen.push(e));
    stub(403, {detail: 'password_change_required'});
    await expect(request('/api/users')).rejects.toMatchObject({status: 403, detail: 'password_change_required'});
    expect(seen[0].detail).toBe('password_change_required');
  });

  it('keeps the token out of persistent storage', async () => {
    setCsrfToken('tok-xyz');
    expect(JSON.stringify(globalThis.localStorage ?? {})).not.toContain('tok-xyz');
  });
});

describe('errorMessage', () => {
  it('maps login errors without revealing which part was wrong', () => {
    expect(errorMessage(new ApiError(401, 'invalid_credentials'))).toBe('Email or password is incorrect.');
    expect(errorMessage(new ApiError(429, 'too_many_attempts'))).toMatch(/Too many/);
  });
  it('maps password policy reasons', () => {
    expect(errorMessage(new ApiError(422, 'password_policy:too_short'))).toMatch(/12 characters/);
    expect(errorMessage(new ApiError(422, 'password_policy:same_as_current'))).toMatch(/different/);
    expect(errorMessage(new ApiError(422, 'password_policy:new_reason'))).toMatch(/policy/);
  });
  it('maps admin guards and falls back safely', () => {
    expect(errorMessage(new ApiError(409, 'last_admin'))).toMatch(/last active administrator/);
    expect(errorMessage(new ApiError(409, 'cannot_modify_self'))).toMatch(/own/);
    expect(errorMessage(new ApiError(500, 'http_500'))).toMatch(/HTTP 500/);
    expect(errorMessage(new TypeError('fetch failed'))).toMatch(/reach the server/);
  });
});
