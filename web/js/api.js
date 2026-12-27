let csrf = null;
let onExpired = () => {};

export const setCsrf = (token) => { csrf = token; };
export const setOnExpired = (fn) => { onExpired = fn; };

export class ApiError extends Error {
  constructor(status, body) {
    const detail = body?.detail;
    super(typeof detail === "string" ? detail : detail?.message ?? "No se ha podido completar la operación");
    this.status = status;
    this.detail = detail;
    this.errors = body?.errors ?? [];
  }
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrf) headers["X-CSRF-Token"] = csrf;
  let response;
  try {
    response = await fetch(`/api/${path}`, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError(0, { detail: "No hay conexión con JOBRADAR. Comprueba que está en marcha." });
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("auth/")) onExpired();
    throw new ApiError(response.status, data);
  }
  return data;
}
