// Thin fetch wrappers around the backend. All routing happens server-side.

import type { Building, RouteResponse, ScheduleResponse, Units } from "./types";

export class ApiError extends Error {
  suggestions: string[];
  query: string | null; // which building name failed, so the UI can fix that field

  constructor(message: string, suggestions: string[] = [], query: string | null = null) {
    super(message);
    this.suggestions = suggestions;
    this.query = query;
  }
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("Can't reach the server. Is the backend running?");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const d = body?.detail;
    if (d && typeof d === "object" && "message" in d) {
      throw new ApiError(d.message, d.suggestions ?? [], d.query ?? null);
    }
    throw new ApiError(`Request failed (${res.status})`);
  }
  return body as T;
}

export function fetchBuildings(): Promise<Building[]> {
  return request("/api/buildings");
}

export function fetchRoute(
  origin: string,
  destination: string,
  accessible: boolean,
  units: Units,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const params = new URLSearchParams({
    origin,
    destination,
    accessible: String(accessible),
    units,
  });
  return request(`/api/route?${params}`, { signal });
}

export function checkSchedule(body: {
  csv: string;
  accessible: boolean;
  speed_mph: number;
  buffer: number;
  units: Units;
}): Promise<ScheduleResponse> {
  return request("/api/schedule", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}
