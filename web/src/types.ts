// Shapes of the JSON the FastAPI backend returns (see campus_nav/api.py).

export type Units = "imperial" | "metric";
export type LatLon = [number, number];

export interface Building {
  name: string;
  lat: number;
  lon: number;
}

export interface RouteResponse {
  origin: Building;
  destination: Building;
  accessible: boolean;
  line: LatLon[];          // full route, in travel order
  stairs: LatLon[][];      // staircase sections (empty for step-free routes)
  connectors: LatLon[][];  // straight bits between building points and the path
  distance_m: number;
  distance_text: string;
  time_min: number;
  time_text: string;
  staircases: number;
  via: string[];
  origin_limited: boolean;
  destination_limited: boolean;
  origin_gap_text: string;
  destination_gap_text: string;
  extra_text: string | null;
}

export type Status = "OK" | "TIGHT" | "LATE" | "CONFLICT";

export interface Session {
  course: string;
  building: string;
  start: string;
  end: string;
}

export interface Transition {
  before: Session;
  after: Session;
  status: Status;
  gap_min: number;
  walk_min: number;
  spare_min: number;
  distance_text: string | null;
  limited: boolean;
}

export interface ScheduleResponse {
  days: { day: string; transitions: Transition[] }[];
}
