/** 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel. The server assigns every level. */
export type Level = 0 | 1 | 2 | 3 | 4;
export type LngLat = [number, number];

export interface Place {
  label: string;
  lon: number;
  lat: number;
}

export interface TripInput {
  origin: Place;
  destination: Place;
  departure: string; // clock time at the origin, YYYY-MM-DDTHH:MM
  loadLb: number;
  intervalMi: number;
}

export interface Checkpoint {
  mile: number;
  lon: number;
  lat: number;
  hour: number; // driving hours after departure
  eta: string;
  time_zone: string;
  stretch_mi: number;
  wind_mph: number;
  gust_mph: number | null;
  rain_in_hr: number;
  snow_in_hr: number;
  level: Level;
  cause: "wind" | "rain" | "snow" | "none";
  load_rule: boolean;
}

export interface Route {
  id: string;
  roads: string[];
  /** The road that sets this route apart when another has the same main roads. */
  via: string | null;
  truck_profile: boolean;
  summary: {
    distance_mi: number;
    hours: number;
    miles_by_level: number[];
    average_risk: number;
    worst_level: Level;
  };
  label_at: LngLat;
  segments: { level: Level; coordinates: LngLat[] }[];
  checkpoints: Checkpoint[];
}

export interface Corridor {
  step_deg: number;
  radius_mi: number;
  points: LngLat[];
}

export interface Plan {
  departure: string;
  time_zone: string;
  load_lb: number;
  interval_mi: number;
  routes: Route[];
  recommendation: { route_id: string; ranking: string[]; travel_advised: boolean; reason: string; caution: string | null };
  corridor: Corridor;
}

export type Condition = "wind" | "rain" | "snow";
export type HeatLayer = "all" | Condition;

export interface Heatmap {
  hours: number;
  /** layers[condition][point][hour] is the risk level times 100. */
  layers: Record<Condition, number[][]>;
}
