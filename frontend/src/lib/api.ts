/**
 * Browser calls use same-origin `/api/v1/*` (proxied by Next.js rewrites to the backend).
 * Server Components use API_INTERNAL_URL inside Docker.
 */
const PUBLIC_API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:4318";

export const API_URL = PUBLIC_API;

function apiBaseUrl(): string {
  if (typeof window !== "undefined") {
    return "";
  }
  return (
    process.env.API_INTERNAL_URL ||
    process.env.NEXT_PUBLIC_API_URL ||
    "http://localhost:4318"
  );
}

/** Absolute URL for downloads/open-in-new-tab from the browser (same-origin proxy). */
export function apiPath(path: string): string {
  const p = path.startsWith("/") ? path : `/${path}`;
  if (typeof window !== "undefined") {
    return p;
  }
  return `${apiBaseUrl()}${p}`;
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${apiBaseUrl()}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      const d = body.detail;
      if (Array.isArray(d)) {
        detail = d
          .map((item) => {
            if (typeof item === "string") return item;
            if (item && typeof item === "object" && "msg" in item) return String(item.msg);
            return "";
          })
          .filter(Boolean)
          .join("; ");
      } else if (typeof d === "object" && d !== null && "message" in d) {
        detail = String(d.message);
      } else if (typeof d === "string") {
        detail = d;
      } else if (body.message) {
        detail = String(body.message);
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
