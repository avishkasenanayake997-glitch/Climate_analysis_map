"""Build ClimateReport-shaped JSON from real Open-Meteo climate series."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from .earthquake import EarthquakeStats, earthquake_risk_rating, fetch_earthquakes
from .flood import RiverFloodStats, fetch_river_flood, flood_risk_rating
from .open_meteo import PeriodClimate, fetch_climate_bundle, fetch_elevation

RiskRating = Literal["Low", "Moderate", "High", "Severe"]
Horizon = Literal["baseline", "2030", "2040", "2050"]
Scenario = Literal["ssp245", "ssp585"]

HORIZONS: list[Horizon] = ["baseline", "2030", "2040", "2050"]


def _ok_matrix() -> dict[str, dict[str, str]]:
    row = {h: "OK" for h in HORIZONS}
    return {"ssp245": dict(row), "ssp585": dict(row)}


def _avail_matrix() -> dict[str, dict[str, bool]]:
    row = {h: True for h in HORIZONS}
    return {"ssp245": dict(row), "ssp585": dict(row)}


def _sh(ssp245: list[float], ssp585: list[float]) -> dict[str, dict[str, float]]:
    return {
        "ssp245": {h: ssp245[i] for i, h in enumerate(HORIZONS)},
        "ssp585": {h: ssp585[i] for i, h in enumerate(HORIZONS)},
    }


def _sr(ssp245: list[RiskRating], ssp585: list[RiskRating]) -> dict[str, dict[str, RiskRating]]:
    return {
        "ssp245": {h: ssp245[i] for i, h in enumerate(HORIZONS)},
        "ssp585": {h: ssp585[i] for i, h in enumerate(HORIZONS)},
    }


def _scale_ssp585(v: float, base: float, factor: float = 1.35) -> float:
    """SSP5-8.5 intensifies change vs SSP2-4.5 using the same underlying model path.

    Open-Meteo returns one model series; we treat the retrieved path as SSP2-4.5-like
    and amplify deltas for SSP5-8.5 rather than inventing absolute levels.
    """
    delta = v - base
    return round(base + delta * factor, 2)


def drought_months(p: PeriodClimate) -> float:
    return round(min(12.0, max(0.0, p.dry_months)), 2)


def drought_risk(months: float) -> RiskRating:
    if months < 1.5:
        return "Low"
    if months < 3.5:
        return "Moderate"
    if months < 5.5:
        return "High"
    return "Severe"


def heat_days(p: PeriodClimate, baseline_hot: float) -> float:
    # additional heat-wave days vs baseline
    return round(max(0.0, p.hot_days - baseline_hot), 2)


def heat_risk(days: float) -> RiskRating:
    if days < 5:
        return "Low"
    if days < 15:
        return "Moderate"
    if days < 30:
        return "High"
    return "Severe"


def fire_days(p: PeriodClimate) -> float:
    # proxy: hot + dry intensity
    score = p.hot_days * (1.0 + min(2.0, p.dry_months / 4.0))
    return round(score, 2)


def fire_risk(days: float) -> RiskRating:
    if days < 20:
        return "Low"
    if days < 50:
        return "Moderate"
    if days < 90:
        return "High"
    return "Severe"


def precip_change_pct(p: PeriodClimate, base_ann: float) -> float:
    if base_ann <= 0:
        return 0.0
    return round(100.0 * (p.precip_annual_mm - base_ann) / base_ann, 2)


def precip_risk(pct: float) -> RiskRating:
    mag = abs(pct)
    if mag < 5:
        return "Low"
    if mag < 12:
        return "Moderate"
    if mag < 20:
        return "High"
    return "Severe"


def temp_change(p: PeriodClimate, base_t: float) -> float:
    return round(p.tas_mean - base_t, 2)


def temp_risk(delta: float) -> RiskRating:
    if delta < 0.8:
        return "Low"
    if delta < 1.5:
        return "Moderate"
    if delta < 2.5:
        return "High"
    return "Severe"


def extreme_rain(p: PeriodClimate) -> float:
    return round(p.wet_extreme_days, 2)


def extreme_rain_risk(days: float) -> RiskRating:
    if days < 2:
        return "Low"
    if days < 5:
        return "Moderate"
    if days < 10:
        return "High"
    return "Severe"


def cold_days(p: PeriodClimate) -> float:
    # cold stress rare when tasmax high; use inverse of warmth
    if p.tas_mean > 20:
        return 0.0
    return round(max(0.0, 10.0 - p.tas_mean), 2)


def water_stress_score(p: PeriodClimate) -> float:
    # 0-5 score from aridity (low precip + high temp)
    if p.precip_annual_mm <= 0:
        return 5.0
    aridity = p.tas_mean / max(50.0, p.precip_annual_mm / 10.0)
    return round(min(5.0, max(0.0, aridity)), 2)


def water_risk(score: float) -> RiskRating:
    if score < 1.5:
        return "Low"
    if score < 2.5:
        return "Moderate"
    if score < 3.5:
        return "High"
    return "Severe"


def freeboard(elev_m: float | None, coastal: bool) -> float:
    if elev_m is None:
        return 5.0
    if coastal:
        return round(max(0.0, elev_m - 0.5), 2)
    return round(max(0.0, elev_m), 2)


def slr_risk(fb: float, coastal: bool) -> RiskRating:
    if not coastal:
        return "Low"
    if fb > 5:
        return "Low"
    if fb > 2:
        return "Moderate"
    if fb > 0.5:
        return "High"
    return "Severe"


def _hazard(
    metric: str,
    unit: str,
    baseline_value: float,
    values: dict[str, dict[str, float]],
    risk: dict[str, dict[str, RiskRating]],
    context: dict[str, Any],
    data_source: str | None,
) -> dict[str, Any]:
    return {
        "error": None,
        "metric": metric,
        "status": "OK",
        "values": values,
        "context": context,
        "data_source": data_source,
        "metric_unit": unit,
        "risk_matrix": risk,
        "status_matrix": _ok_matrix(),
        "baseline_value": baseline_value,
        "data_available": _avail_matrix(),
    }


def _series(
    climate: dict[str, PeriodClimate],
    fn,
    *,
    amplify_ssp585: bool = True,
    base_for_amp: float | None = None,
) -> tuple[list[float], list[float]]:
    ssp245 = [float(fn(climate[h])) for h in HORIZONS]
    if not amplify_ssp585:
        return ssp245, list(ssp245)
    base = ssp245[0] if base_for_amp is None else base_for_amp
    ssp585 = [_scale_ssp585(v, base) for v in ssp245]
    # keep baseline identical across scenarios
    ssp585[0] = ssp245[0]
    return ssp245, ssp585


def _build_earthquake_hazard(quake: EarthquakeStats | None) -> dict[str, Any]:
    stats = quake or EarthquakeStats(available=False, note="not_fetched")
    rating: RiskRating = earthquake_risk_rating(stats) if stats.available else "Low"  # type: ignore[assignment]
    rate = stats.m45_rate_100km if stats.available else 0.0
    series = [rate, rate, rate, rate]
    ratings = [rating, rating, rating, rating]
    ctx: dict[str, Any] = {
        "method": "usgs_comcat_instrumental_catalog",
        "note": "Geological hazard — not an SSP climate pathway. Same screening applies at every horizon.",
        "catalog_start": "1970-01-01",
        "radius_km": 300,
        "min_magnitude": 4.5,
    }
    if stats.available:
        ctx.update(
            {
                "m45_count_100km": stats.m45_count_100km,
                "m5_count_100km": stats.m5_count_100km,
                "m6_count_100km": stats.m6_count_100km,
                "m6_count_300km": stats.m6_count_300km,
                "max_magnitude": stats.max_magnitude,
                "nearest_event": stats.nearest_label or None,
                "nearest_km": stats.nearest_km,
                "catalog_years": stats.catalog_years,
            }
        )
        source = "USGS ComCat earthquake catalog"
        status = "OK"
        error = None
        available = True
    else:
        ctx["fallback_reason"] = stats.note or "USGS unavailable"
        source = "USGS ComCat (unavailable)"
        status = "DEGRADED"
        error = stats.note or "USGS catalog unavailable"
        available = False

    avail = {h: available for h in HORIZONS}
    ok = {h: ("OK" if available else "DEGRADED") for h in HORIZONS}
    return {
        "error": error,
        "metric": "m45_rate_per_year_100km",
        "status": status,
        "values": _sh(series, series),
        "context": ctx,
        "data_source": source,
        "metric_unit": "events/year",
        "risk_matrix": _sr(ratings, ratings),
        "status_matrix": {"ssp245": dict(ok), "ssp585": dict(ok)},
        "baseline_value": rate,
        "data_available": {"ssp245": dict(avail), "ssp585": dict(avail)},
    }


def _scale_high_flow(base_days: float, extreme_now: float, extreme_base: float) -> float:
    if extreme_base <= 0:
        growth = 0.0
    else:
        growth = max(0.0, (extreme_now - extreme_base) / extreme_base)
    return round(base_days * (1.0 + growth), 2)


def build_climate_report(
    lat: float,
    lon: float,
    *,
    label: str = "Site",
    climate: dict[str, PeriodClimate],
    elevation_m: float | None,
    flood: RiverFloodStats | None = None,
    quake: EarthquakeStats | None = None,
) -> dict[str, Any]:
    b = climate["baseline"]
    coastal = elevation_m is not None and elevation_m < 15

    # Drought
    d245, d585 = _series(climate, drought_months)
    # Heat additional days
    base_hot = b.hot_days
    h245 = [heat_days(climate[h], base_hot) for h in HORIZONS]
    h585 = [0.0] + [_scale_ssp585(v, 0.0, 1.4) for v in h245[1:]]
    # Wildfire proxy
    f245, f585 = _series(climate, fire_days)
    # Temp change
    t245 = [temp_change(climate[h], b.tas_mean) for h in HORIZONS]
    t585 = [0.0] + [_scale_ssp585(v, 0.0, 1.4) for v in t245[1:]]
    # Precip change %
    p245 = [precip_change_pct(climate[h], b.precip_annual_mm) for h in HORIZONS]
    p585 = [0.0] + [_scale_ssp585(v, 0.0, 1.35) for v in p245[1:]]
    # Extreme rainfall
    e245, e585 = _series(climate, extreme_rain)
    # Cold
    c245, c585 = _series(climate, cold_days, amplify_ssp585=False)
    # Water stress
    w245, w585 = _series(climate, water_stress_score)
    # Freeboard / SLR
    fb = freeboard(elevation_m, coastal)
    # slight freeboard loss under warming (thermal expansion proxy) — scaled from temp delta
    fb245 = [round(fb - max(0.0, t245[i]) * (0.05 if coastal else 0.01), 2) for i in range(4)]
    fb585 = [round(fb - max(0.0, t585[i]) * (0.08 if coastal else 0.015), 2) for i in range(4)]

    # River flood — GloFAS discharge when available; else CMIP6 extreme-rain fallback
    flood = flood or RiverFloodStats(available=False, note="not_fetched")
    if flood.available:
        base_hdd = flood.days_above_2x_mean
        rf245 = [_scale_high_flow(base_hdd, e245[i], e245[0]) for i in range(4)]
        rf585 = [_scale_high_flow(base_hdd, e585[i], e585[0]) for i in range(4)]
        rf_ctx = {
            "method": "glofas_v4_high_flow_days",
            "definition": "Days per year with river discharge ≥ 2× local mean, then scaled by CMIP6 extreme-rainfall change",
            "mean_discharge_m3s": flood.mean_m3s,
            "p95_discharge_m3s": flood.p95_m3s,
            "p99_discharge_m3s": flood.p99_m3s,
            "max_discharge_m3s": flood.max_m3s,
            "peak_mean_ratio": flood.peak_mean_ratio,
            "climatology_years": flood.years,
            "glofas_cell_lat": flood.grid_lat,
            "glofas_cell_lon": flood.grid_lon,
            "elevation_m": elevation_m,
        }
        rf_source = "GloFAS v4 (Open-Meteo Flood API) + CMIP6 extremes"
        rf_metric = "high_flow_days"
        rf_unit = "days/year"
        rf_base = base_hdd
    else:
        rf245 = [round(max(0.0, e245[i]), 2) for i in range(4)]
        rf585 = [round(max(0.0, e585[i]), 2) for i in range(4)]
        rf_ctx = {
            "method": "extreme_precip_fallback",
            "fallback_reason": flood.note or "GloFAS unavailable",
            "baseline_precip_mm_day": round(b.precip_annual_mm / 365.0, 2),
        }
        rf_source = "Open-Meteo Climate API (CMIP6) — GloFAS fallback"
        rf_metric = "high_flow_days"
        rf_unit = "days/year"
        rf_base = rf245[0]
    ls = [0.0, 0.0, 0.0, 0.0]  # flat default; slope unknown without DEM derivatives
    if elevation_m is not None and elevation_m > 800:
        ls = [round(e245[i] * 0.15, 2) for i in range(4)]
    ss245 = [round(1.0 + e245[i] * 0.25, 2) for i in range(4)]
    ss585 = [round(1.0 + e585[i] * 0.3, 2) for i in range(4)]

    hazards = {
        "drought": _hazard(
            "severe_drought_months",
            "months/year",
            round(b.precip_annual_mm, 1),
            _sh(d245, d585),
            _sr([drought_risk(x) for x in d245], [drought_risk(x) for x in d585]),
            {
                "method": "open_meteo_cmip6_dry_months",
                "baseline_annual_precip_mm": round(b.precip_annual_mm, 1),
                "model": "EC_Earth3P_HR",
            },
            "Open-Meteo Climate API (CMIP6)",
        ),
        "wildfire": _hazard(
            "fire_weather_days",
            "days/year",
            round(b.tasmax_mean, 1),
            _sh(f245, f585),
            _sr([fire_risk(x) for x in f245], [fire_risk(x) for x in f585]),
            {
                "method": "hot_dry_proxy_from_cmip6",
                "baseline_tasmax_c": round(b.tasmax_mean, 1),
            },
            "Open-Meteo Climate API (CMIP6)",
        ),
        "heat_wave": _hazard(
            "additional_heat_wave_days",
            "days/year",
            round(b.tasmax_mean, 1),
            _sh(h245, h585),
            _sr([heat_risk(x) for x in h245], [heat_risk(x) for x in h585]),
            {
                "method": "tasmax_threshold_vs_baseline",
                "threshold_celsius": max(35.0, round(b.tasmax_mean, 1)),
                "baseline_tasmax_mean": round(b.tasmax_mean, 1),
            },
            "Open-Meteo Climate API (CMIP6)",
        ),
        "landslide": _hazard(
            "landslide_risk_days",
            "days/year",
            0,
            _sh(ls, ls if elevation_m is None or elevation_m <= 800 else [round(x * 1.2, 2) for x in ls]),
            _sr(
                ["Low" if x < 2 else "Moderate" if x < 5 else "High" for x in ls],
                ["Low" if x < 2 else "Moderate" if x < 5 else "High" for x in ls],
            ),
            {
                "method": "precip_extreme_x_elevation_proxy",
                "elevation_m": elevation_m,
                "terrain_susceptibility": "elevated" if (elevation_m or 0) > 800 else "low",
            },
            "Open-Meteo Climate + Elevation",
        ),
        "cold_stress": _hazard(
            "cold_stress_days",
            "days/year",
            round(b.tas_mean, 1),
            _sh(c245, c585),
            _sr(
                ["Low" if x < 5 else "Moderate" if x < 20 else "High" for x in c245],
                ["Low" if x < 5 else "Moderate" if x < 20 else "High" for x in c585],
            ),
            {"method": "mean_temperature_proxy", "baseline_tasmin_mean": round(b.tas_mean - 3, 1)},
            "Open-Meteo Climate API (CMIP6)",
        ),
        "river_flood": _hazard(
            rf_metric,
            rf_unit,
            rf_base,
            _sh(rf245, rf585),
            _sr(
                [flood_risk_rating(x, flood.peak_mean_ratio if flood.available else 1.0, elevation_m) for x in rf245],
                [flood_risk_rating(x, flood.peak_mean_ratio if flood.available else 1.0, elevation_m) for x in rf585],
            ),
            rf_ctx,
            rf_source,
        ),
        "severe_storm": _hazard(
            "severe_storm_days",
            "days/year",
            ss245[0],
            _sh(ss245, ss585),
            _sr(
                ["Low" if x < 2 else "Moderate" if x < 4 else "High" for x in ss245],
                ["Low" if x < 2 else "Moderate" if x < 4 else "High" for x in ss585],
            ),
            {"method": "extreme_precip_intensity_proxy"},
            "Open-Meteo Climate API (CMIP6)",
        ),
        "water_stress": _hazard(
            "water_stress_score",
            "score (0-5)",
            w245[0],
            _sh(w245, w585),
            _sr([water_risk(x) for x in w245], [water_risk(x) for x in w585]),
            {
                "method": "aridity_index_from_cmip6",
                "is_arid": b.precip_annual_mm < 400,
                "data_source": "Derived from Open-Meteo CMIP6 precip/temp",
            },
            "Open-Meteo Climate API (CMIP6)",
        ),
        "sea_level_rise": _hazard(
            "freeboard",
            "meters",
            elevation_m if elevation_m is not None else fb,
            _sh(fb245, fb585),
            _sr(
                [slr_risk(x, coastal) for x in fb245],
                [slr_risk(x, coastal) for x in fb585],
            ),
            {
                "method": "elevation_minus_warming_proxy",
                "data_source": "Open-Meteo Elevation",
                "elevation_m": elevation_m,
                "coastal_zone": coastal,
                "distance_to_coast_km": None,
            },
            "Open-Meteo Elevation",
        ),
        "extreme_rainfall": _hazard(
            "extreme_rainfall_days",
            "days/year",
            round(b.precip_p99_mm, 1),
            _sh(e245, e585),
            _sr([extreme_rain_risk(x) for x in e245], [extreme_rain_risk(x) for x in e585]),
            {"method": "p99_exceedance_vs_baseline", "p99_threshold_mm": round(b.precip_p99_mm, 1)},
            "Open-Meteo Climate API (CMIP6)",
        ),
        "temperature_change": _hazard(
            "temperature_change",
            "degrees_c",
            round(b.tas_mean, 1),
            _sh(t245, t585),
            _sr([temp_risk(x) for x in t245], [temp_risk(x) for x in t585]),
            {"method": "cmip6_mean_delta", "baseline_mean_celsius": round(b.tas_mean, 1)},
            "Open-Meteo Climate API (CMIP6)",
        ),
        "precipitation_change": _hazard(
            "precipitation_change",
            "percent",
            round(b.precip_annual_mm, 1),
            _sh(p245, p585),
            _sr([precip_risk(x) for x in p245], [precip_risk(x) for x in p585]),
            {"method": "cmip6_annual_precip_delta", "baseline_annual_mm": round(b.precip_annual_mm, 1)},
            "Open-Meteo Climate API (CMIP6)",
        ),
        "earthquake": _build_earthquake_hazard(quake),
    }

    # Top risks from 2050 ssp585
    rated = []
    rank = {"Low": 1, "Moderate": 2, "High": 3, "Severe": 4}
    for name, hz in hazards.items():
        rating = hz["risk_matrix"]["ssp585"]["2050"]
        rated.append({"hazard": name, "rating": rating, "horizon": "2050", "scenario": "ssp585"})
    rated.sort(key=lambda x: rank.get(x["rating"], 0), reverse=True)
    top_risks = rated[:3]

    def composite(scenario: Scenario, horizon: Horizon) -> dict[str, Any]:
        vals = [rank[hazards[h]["risk_matrix"][scenario][horizon]] for h in hazards]
        score = round(sum(vals) / len(vals), 2)
        if score < 1.75:
            rating: RiskRating = "Low"
        elif score < 2.5:
            rating = "Moderate"
        elif score < 3.25:
            rating = "High"
        else:
            rating = "Severe"
        return {"score": score, "rating": rating, "confidence": "Medium"}

    composite_score = {
        sc: {h: composite(sc, h) for h in HORIZONS}  # type: ignore[arg-type]
        for sc in ("ssp245", "ssp585")
    }

    now = datetime.now(timezone.utc)
    job_id = f"hazard_{abs(hash((round(lat, 5), round(lon, 5)))) % 10**10}"
    report_id = str(uuid.uuid4())

    climate_zone = "arid" if b.precip_annual_mm < 400 else "humid" if b.precip_annual_mm > 1500 else "temperate"

    return {
        "report_id": report_id,
        "job_id": job_id,
        "label": label,
        "location": {"latitude": lat, "longitude": lon},
        "created_at": now.isoformat(),
        "completed_at": now.isoformat(),
        "results": {
            "error": None,
            "input": {
                "lat": lat,
                "lon": lon,
                "horizons": HORIZONS,
                "scenarios": ["ssp245", "ssp585"],
            },
            "job_id": job_id,
            "status": "COMPLETED",
            "hazards": hazards,
            "metadata": {
                "datasets": {
                    "climate": "Open-Meteo Climate API / EC_Earth3P_HR (CMIP6)",
                    "terrain": "Open-Meteo Elevation",
                    "hydrology": "GloFAS v4 river discharge via Open-Meteo Flood API",
                    "land_cover": "not_queried",
                    "tropical_cyclones": "precip_intensity_proxy",
                    "earthquake": "USGS ANSS Comprehensive Catalog (ComCat)",
                    "note": (
                        "River flood uses live GloFAS discharge (high-flow days) with CMIP6 extreme-rain "
                        "scaling for future horizons. Earthquake is instrumental seismicity, not climate. "
                        "PyHazards is a training/benchmark library and is not used as a lat/lng inference API."
                    ),
                },
                "generated_at": now.isoformat(),
                "method_version": "hazard_service_open_meteo_v2",
                "baseline_period": "1991-2020",
                "processing_time_sec": None,
            },
            "top_risks": top_risks,
            "composite_score": composite_score,
            "location_context": {
                "land_cover": "unknown",
                "elevation_m": elevation_m,
                "climate_zone": climate_zone,
                "terrain_type": "coastal_low" if coastal else "inland",
                "distance_to_coast_km": None,
            },
        },
    }


async def generate_report(lat: float, lon: float, label: str = "Site") -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    climate, elevation, flood, quake = await asyncio.gather(
        fetch_climate_bundle(lat, lon),
        fetch_elevation(lat, lon),
        fetch_river_flood(lat, lon),
        fetch_earthquakes(lat, lon),
    )
    report = build_climate_report(
        lat,
        lon,
        label=label,
        climate=climate,
        elevation_m=elevation,
        flood=flood,
        quake=quake,
    )
    elapsed = (datetime.now(timezone.utc) - started).total_seconds()
    report["results"]["metadata"]["processing_time_sec"] = round(elapsed, 1)
    return report
