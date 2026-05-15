const DEFAULT_TIMEOUT_MS = 120_000; // 2 min — model analysis / AI calls can be long

export interface ApiFetchOptions extends RequestInit {
  timeoutMs?: number;
}

/** fetch wrapper with a timeout. No auth — this is a single-user demo. */
export const apiFetch = async (
  input: RequestInfo | URL,
  init?: ApiFetchOptions,
): Promise<Response> => {
  const controller = new AbortController();
  const timeoutMs = init?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    return await fetch(input, {
      ...init,
      signal: init?.signal ?? controller.signal,
    });
  } finally {
    clearTimeout(timer);
  }
};

/** JSON GET helper — throws a readable error on non-2xx. */
export const apiGet = async <T>(url: string): Promise<T> => {
  const res = await apiFetch(url);
  if (!res.ok) throw new Error(await parseApiError(res));
  return res.json() as Promise<T>;
};

/** JSON POST helper — throws a readable error on non-2xx. */
export const apiPost = async <T>(url: string, body?: unknown): Promise<T> => {
  const res = await apiFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseApiError(res));
  return res.json() as Promise<T>;
};

/** Download a binary resource as a blob URL the browser can open. */
export const apiDownloadBlob = async (url: string): Promise<string> => {
  const res = await apiFetch(url, { method: 'GET' });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
};

/** Best-effort error parsing — backend may return JSON {detail} or plain text. */
export const parseApiError = async (res: Response): Promise<string> => {
  try {
    const data = await res.clone().json();
    return data.detail || data.error || data.message || `HTTP ${res.status}`;
  } catch {
    try {
      const text = await res.text();
      return text || `HTTP ${res.status}`;
    } catch {
      return `HTTP ${res.status}`;
    }
  }
};
