import type { Heatmap, Place, Plan, TripInput } from "./types";

export class ApiError extends Error {
  fields: Record<string, string>;
  constructor(message: string, fields: Record<string, string> = {}) {
    super(message);
    this.fields = fields;
  }
}

/** Field errors arrive as strings, lists or nested objects. Keep the first message. */
function firstMessage(value: unknown): string {
  if (typeof value === "string") return value;
  if (value && typeof value === "object") return firstMessage(Object.values(value)[0]);
  return "Please check this field.";
}

async function call<T>(url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      method: body ? "POST" : "GET",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError("Could not reach the server. Check your connection and try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    const fields = Object.entries(data?.fields ?? {}).map(([k, v]) => [k, firstMessage(v)]);
    throw new ApiError(data?.error ?? "Something went wrong. Please try again.", Object.fromEntries(fields));
  }
  return data as T;
}

const point = ({ lon, lat }: Place) => ({ lon, lat });

export const searchPlaces = (query: string, signal: AbortSignal) =>
  call<{ places: Place[] }>(`/api/places?q=${encodeURIComponent(query)}`, undefined, signal).then((r) => r.places);

export const createPlan = (trip: TripInput, signal: AbortSignal) =>
  call<Plan>(
    "/api/plans",
    {
      origin: point(trip.origin),
      destination: point(trip.destination),
      departure: trip.departure,
      load_lb: trip.loadLb,
      interval_mi: trip.intervalMi,
    },
    signal,
  );

export const fetchHeatmap = (plan: Plan, signal: AbortSignal) =>
  call<Heatmap>(
    "/api/heatmap",
    { points: plan.corridor.points, departure: plan.departure, load_lb: plan.load_lb },
    signal,
  );
