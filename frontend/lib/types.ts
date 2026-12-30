export type Rating = "Low" | "Moderate" | "High" | "Severe";
export type Horizon = "baseline" | "2030" | "2040" | "2050";
/** ssp245 = the model run as retrieved; ssp585 = the same run with its changes amplified. */
export type Case = "ssp245" | "ssp585";

export type Hazard = {
  status: string;
  values: Record<Case, Record<Horizon, number>>;
  risk_matrix: Record<Case, Record<Horizon, Rating>>;
  data_source: string | null;
};

export type Report = {
  completed_at: string;
  results: {
    hazards: Record<string, Hazard>;
    composite_score: Record<Case, Record<Horizon, { score: number; rating: Rating }>>;
  };
};

export type Coords = { lat: number; lon: number };
export type Place = { name: string; country: string | null; admin1: string | null; latitude: number; longitude: number };
