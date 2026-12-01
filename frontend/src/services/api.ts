const CSRF_COOKIE_NAME = 'vaultrag_csrf_token';
const CSRF_HEADER_NAME = 'X-CSRF-Token';
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS', 'TRACE']);

let onUnauthorizedHandler: (() => void) | null = null;
let refreshPromise: Promise<boolean> | null = null;

export function registerUnauthorizedHandler(handler: () => void): () => void {
  onUnauthorizedHandler = handler;
  return () => {
    if (onUnauthorizedHandler === handler) {
      onUnauthorizedHandler = null;
    }
  };
}

export function getCsrfToken(): string | null {
  if (typeof document === 'undefined' || !document.cookie) return null;
  const prefix = `${CSRF_COOKIE_NAME}=`;
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

export function buildAuthHeaders(
  method: string,
  extraHeaders?: HeadersInit,
  isFormData = false
): Headers {
  const headers = new Headers(extraHeaders || {});
  if (!isFormData && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  if (!SAFE_METHODS.has(method.toUpperCase())) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has(CSRF_HEADER_NAME)) {
      headers.set(CSRF_HEADER_NAME, csrf);
    }
  }
  return headers;
}

export async function extractErrorMessage(response: Response): Promise<string> {
  const fallback = response.statusText || `Request failed (${response.status})`;
  const text = await response.text();
  if (!text) return fallback;

  try {
    const data = JSON.parse(text) as {
      detail?: unknown;
      message?: unknown;
    };
    if (typeof data.detail === 'string') return data.detail;
    if (Array.isArray(data.detail)) {
      return data.detail
        .map((entry: unknown) => {
          if (typeof entry === 'object' && entry !== null) {
            const item = entry as { msg?: unknown; loc?: unknown };
            if (typeof item.msg === 'string') {
              const loc = Array.isArray(item.loc)
                ? `${item.loc.join('.')}: `
                : '';
              return `${loc}${item.msg}`;
            }
          }
          return JSON.stringify(entry);
        })
        .join('; ');
    }
    if (typeof data.message === 'string') return data.message;
  } catch {
    return text.trimStart().startsWith('<') ? fallback : text;
  }

  return fallback;
}

export async function attemptSessionRefresh(): Promise<boolean> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const response = await fetch('/api/v1/auth/refresh', {
        method: 'POST',
        credentials: 'include',
        headers: buildAuthHeaders('POST'),
      });
      return response.ok;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {},
  allowRefresh = true
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const isFormData = options.body instanceof FormData;
  const headers = buildAuthHeaders(method, options.headers, isFormData);

  const response = await fetch(endpoint, {
    ...options,
    method,
    headers,
    credentials: 'include',
  });

  const isAuthBypassEndpoint =
    endpoint.startsWith('/api/v1/auth/login') ||
    endpoint.startsWith('/api/v1/auth/refresh') ||
    endpoint.startsWith('/api/v1/auth/logout');

  if (response.status === 401 && !isAuthBypassEndpoint) {
    if (allowRefresh) {
      const refreshed = await attemptSessionRefresh();
      if (refreshed) {
        return apiFetch<T>(endpoint, options, false);
      }
    }
    onUnauthorizedHandler?.();
    throw new Error('Session expired. Please log in again.');
  }

  if (!response.ok) {
    const errorDetail = await extractErrorMessage(response);
    throw new Error(errorDetail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  if (!text) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}
