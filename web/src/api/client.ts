export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public fields: Record<string, string> = {},
    public mfaRequired = false,
  ) {
    super(message);
  }
}

function cookie(name: string): string {
  const match = document.cookie.split("; ").find((c) => c.startsWith(name + "="));
  return match ? decodeURIComponent(match.split("=")[1]) : "";
}

async function ensureCsrf(): Promise<string> {
  if (!cookie("csrftoken")) await fetch("/api/v1/auth/csrf", { credentials: "same-origin" });
  return cookie("csrftoken");
}

export async function api<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = init.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  const isForm = init.body instanceof FormData; // the browser sets the multipart boundary itself
  if (init.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRFToken"] = await ensureCsrf();

  const response = await fetch(`/api/v1${path}`, {
    method,
    headers,
    credentials: "same-origin",
    body: init.body === undefined ? undefined : isForm ? (init.body as FormData) : JSON.stringify(init.body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const fields = fieldErrors(data);
    const first = Object.entries(fields)[0];
    const message = messageFrom(data) || (first ? `${label(first[0])}: ${first[1]}` : `Request failed (${response.status})`);
    const mfa = !!(data && typeof data === "object" && (data as { mfa_required?: boolean }).mfa_required);
    throw new ApiError(response.status, message, fields, mfa);
  }
  return data as T;
}

function messageFrom(data: unknown): string {
  if (data && typeof data === "object") {
    const detail = (data as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return "";
}

function label(field: string): string {
  const text = field.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Django REST Framework reports validation as {field: ["message", ...]}. */
function fieldErrors(data: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  if (data && typeof data === "object") {
    for (const [key, value] of Object.entries(data as Record<string, unknown>)) {
      if (key === "detail") continue;
      const text = Array.isArray(value) ? String(value[0] ?? "") : typeof value === "string" ? value : "";
      if (text) out[key] = text;
    }
  }
  return out;
}
