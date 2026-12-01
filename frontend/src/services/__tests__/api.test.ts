import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiFetch, getCsrfToken, registerUnauthorizedHandler } from '../api';

describe('apiFetch cookie & CSRF handling', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.cookie =
      'vaultrag_csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
  });

  it('extracts CSRF token from cookie and sends X-CSRF-Token on POST', async () => {
    document.cookie = 'vaultrag_csrf_token=csrf-secret-123; path=/';
    expect(getCsrfToken()).toBe('csrf-secret-123');

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    );
    vi.stubGlobal('fetch', fetchMock);

    await apiFetch<{ ok: boolean }>('/api/v1/query', {
      method: 'POST',
      body: JSON.stringify({ query: 'hello' }),
    });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe('include');
    const headers = init.headers as Headers;
    expect(headers.get('X-CSRF-Token')).toBe('csrf-secret-123');
  });

  it('preserves backend 401 message on /api/v1/auth/login without triggering unauthorized logout', async () => {
    const onUnauth = vi.fn();
    const unregister = registerUnauthorizedHandler(onUnauth);

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: 'Invalid email or password' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      })
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      apiFetch('/api/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email: 'a@b.com', password: 'wrong' }),
      })
    ).rejects.toThrow('Invalid email or password');

    expect(onUnauth).not.toHaveBeenCalled();
    unregister();
  });

  it('formats FastAPI 422 validation error arrays cleanly', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: [{ loc: ['body', 'query'], msg: 'Field required' }],
        }),
        { status: 422, headers: { 'Content-Type': 'application/json' } }
      )
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(apiFetch('/api/v1/query', { method: 'POST' })).rejects.toThrow(
      'body.query: Field required'
    );
  });
});
