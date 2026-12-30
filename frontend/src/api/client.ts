// HTTP-клієнт: access-токен лише в пам'яті, refresh-токен у httpOnly cookie.

const BASE = "/api/v1";
let accessToken: string | null = null;
let refreshing: Promise<boolean> | null = null;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const setToken = (token: string | null) => { accessToken = token; };

/** Один спільний запит на оновлення: refresh-токен одноразовий. */
export function refreshSession(): Promise<boolean> {
  // Замок спільний для всіх вкладок: інакше друга надішле вже використаний токен і вийде з акаунта
  const request = () => fetch(`${BASE}/auth/refresh`, { method: "POST" });
  const locked = async () => (navigator.locks ? await navigator.locks.request("mm-refresh", request) : await request());
  refreshing ??= locked()
    .then(async (r) => {
      accessToken = r.ok ? (await r.json()).access_token : null;
      return r.ok;
    })
    .catch(() => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

/** Зв'язок інколи зникає на мить: читання пробуємо ще раз, запис не повторюємо, бо він міг дійти. */
async function request(url: string, init: RequestInit): Promise<Response> {
  for (let left = init.method === "GET" ? 1 : 0; ; left--) {
    try {
      return await fetch(url, init);
    } catch {
      if (left <= 0) throw new ApiError(0, "Немає зв'язку із сайтом. Перевірте інтернет і спробуйте ще раз.");
      await new Promise((done) => setTimeout(done, 500));
    }
  }
}

async function send(path: string, method: string, body?: unknown, retry = true): Promise<Response> {
  const headers: Record<string, string> = {};
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const file = body instanceof Blob;
  if (body !== undefined && !file) headers["Content-Type"] = "application/json";
  const response = await request(BASE + path, { method, headers, body: body === undefined ? undefined : file ? body : JSON.stringify(body) });
  if (response.status === 401 && retry && accessToken && (await refreshSession())) {
    return send(path, method, body, false);
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, data?.error?.message ?? "Сервер недоступний. Спробуйте ще раз.");
  }
  return response;
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await send(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export async function download(path: string, filename: string) {
  const url = URL.createObjectURL(await (await send(path, "GET")).blob());
  Object.assign(document.createElement("a"), { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
