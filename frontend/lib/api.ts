import type { Coords, Place, Report } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.error || "Something went wrong. Try again.");
  return body as T;
}

export const fetchReport = ({ lat, lon }: Coords) =>
  request<Report>("/api/report", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ latitude: lat, longitude: lon }),
  });

export const searchPlaces = async (q: string, signal: AbortSignal) =>
  (await request<{ items: Place[] }>(`/api/places?q=${encodeURIComponent(q)}`, { signal })).items;
