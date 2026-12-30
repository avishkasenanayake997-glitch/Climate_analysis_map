"use client";

import { useState } from "react";
import clsx from "clsx";
import { Activity, CloudDrizzle, CloudLightning, CloudRain, Droplets, Flame, Mountain, Snowflake, Sun, Thermometer, ThermometerSun, Waves, WavesLadder, type LucideIcon } from "lucide-react";
import type { Case, Horizon, Rating, Report } from "@/lib/types";

const HORIZONS: Array<{ key: Horizon; label: string }> = [
  { key: "baseline", label: "Baseline" },
  { key: "2030", label: "2030" },
  { key: "2040", label: "2040" },
  { key: "2050", label: "2050" },
];

const CASES: Array<{ key: Case; label: string; note: string }> = [
  { key: "ssp245", label: "Model run", note: "Projections as they come from the climate model." },
  { key: "ssp585", label: "Amplified case", note: "The same model run with most projected changes increased by about 35–40%, as a stress test." },
];

const RATING: Record<Rating, string> = {
  Low: "bg-mint-100 text-forest-700",
  Moderate: "bg-[#fbf3df] text-[#7a5711]",
  High: "bg-[#f6dccf] text-rust-600",
  Severe: "bg-rust-600 text-white",
};
const NO_DATA = "bg-ink-100 text-ink-500";

const num = (v: number) => v.toLocaleString("en-US", { maximumFractionDigits: 1 });
const signed = (v: number) => (v > 0 ? "+" : "") + num(v);

const HAZARDS: Array<{ key: string; label: string; icon: LucideIcon; unit: string; format?: (v: number) => string }> = [
  { key: "river_flood", label: "River flood", icon: Waves, unit: "high-flow days a year" },
  { key: "extreme_rainfall", label: "Extreme rainfall", icon: CloudRain, unit: "extreme rain days a year" },
  { key: "severe_storm", label: "Severe storm", icon: CloudLightning, unit: "storm days a year" },
  { key: "heat_wave", label: "Heat wave", icon: ThermometerSun, unit: "extra hot days a year" },
  { key: "drought", label: "Drought", icon: Sun, unit: "dry months a year" },
  { key: "wildfire", label: "Wildfire", icon: Flame, unit: "fire weather days a year" },
  { key: "water_stress", label: "Water stress", icon: Droplets, unit: "out of 5" },
  { key: "sea_level_rise", label: "Sea level rise", icon: WavesLadder, unit: "m above sea level" },
  { key: "temperature_change", label: "Temperature change", icon: Thermometer, unit: "°C from baseline", format: signed },
  { key: "precipitation_change", label: "Rainfall change", icon: CloudDrizzle, unit: "% from baseline", format: signed },
  { key: "landslide", label: "Landslide", icon: Mountain, unit: "risk days a year" },
  { key: "cold_stress", label: "Cold stress", icon: Snowflake, unit: "cold stress days a year" },
  { key: "earthquake", label: "Earthquake", icon: Activity, unit: "M4.5+ quakes a year within 100 km" },
];

export function HazardCards({ report }: { report: Report }) {
  const [active, setActive] = useState<Case>("ssp245");
  const { hazards, composite_score } = report.results;
  const overall = composite_score[active]["2050"].rating;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Projection" className="inline-flex rounded-xl border border-ink-200 p-1 text-sm">
          {CASES.map((c) => (
            <button
              key={c.key}
              type="button"
              aria-pressed={active === c.key}
              onClick={() => setActive(c.key)}
              className={clsx("rounded-lg px-3 py-1.5 font-medium transition", active === c.key ? "bg-forest-900 text-white" : "text-ink-700 hover:bg-mint-50")}
            >
              {c.label}
            </button>
          ))}
        </div>
        <p className="text-sm text-ink-700">
          Overall risk by 2050 <span className={clsx("ml-1.5 rounded-md px-2 py-1 text-xs font-semibold", RATING[overall])}>{overall}</span>
        </p>
      </div>
      <p className="mt-3 text-sm text-ink-500">{CASES.find((c) => c.key === active)?.note}</p>

      <ul className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {HAZARDS.map(({ key, label, icon: Icon, unit, format = num }) => {
          const hz = hazards[key];
          const ok = hz?.status === "OK";
          return (
            <li key={key} className="flex flex-col rounded-2xl border border-ink-200/70 bg-white p-5 shadow-card">
              <div className="flex items-center gap-2.5">
                <Icon className="h-5 w-5 shrink-0 text-forest-600" aria-hidden />
                <h3 className="font-display text-sm font-semibold text-forest-900">{label}</h3>
              </div>
              {ok ? (
                <>
                  <p className="mt-4 font-display text-2xl font-bold tabular-nums text-forest-900">{format(hz.values[active]["2050"])}</p>
                  <p className="text-xs text-ink-500">{unit}{key === "earthquake" ? "" : ", by 2050"}</p>
                </>
              ) : (
                <p className="mt-4 text-sm text-ink-500">Data for this hazard is unavailable right now.</p>
              )}
              <dl className="mt-auto space-y-1.5 pt-4">
                {HORIZONS.map((h) => {
                  const rating = ok ? hz.risk_matrix[active][h.key] : null;
                  return (
                    <div key={h.key} className="flex items-center justify-between text-xs">
                      <dt className="text-ink-500">{h.label}</dt>
                      <dd className={clsx("w-20 rounded-md py-0.5 text-center font-semibold", rating ? RATING[rating] : NO_DATA)}>{rating ?? "No data"}</dd>
                    </div>
                  );
                })}
              </dl>
            </li>
          );
        })}
      </ul>

      <p className="mt-5 max-w-3xl text-xs leading-relaxed text-ink-500">
        Screening estimates, not a site survey. Baseline is 1991–2020. Climate: Open-Meteo CMIP6 (EC-Earth3P-HR). River flow: GloFAS v4. Earthquakes: USGS catalog since 1970, the same at every date because they are not driven by climate. Storm, wildfire, landslide and cold stress are approximated from rainfall, temperature and elevation.
      </p>
    </div>
  );
}
