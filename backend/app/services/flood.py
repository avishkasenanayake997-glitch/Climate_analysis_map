"""Live river-flood screening from GloFAS via the Open-Meteo Flood API."""

from __future__ import annotations

import os
import statistics
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

from .open_meteo import _get_json

FLOOD_URL = os.getenv("OPEN_METEO_FLOOD_URL", "https://flood-api.open-meteo.com/v1/flood")

# GloFAS v4 seamless reanalysis starts 1984; keep a recent climatology window.
FLOOD_START = date(2015, 1, 1)
FLOOD_END = date(2024, 12, 31)


@dataclass
class RiverFloodStats:
    available: bool
    mean_m3s: float = 0.0
    p95_m3s: float = 0.0
    p99_m3s: float = 0.0
    max_m3s: float = 0.0
    days_above_2x_mean: float = 0.0
    peak_mean_ratio: float = 0.0
    years: float = 0.0
    grid_lat: float | None = None
    grid_lon: float | None = None
    note: str = ""


def _percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round(p / 100.0 * (len(sorted_vals) - 1)))))
    return float(sorted_vals[idx])


async def fetch_river_flood(lat: float, lon: float) -> RiverFloodStats:
    """Daily GloFAS river discharge (~5 km) → high-flow climatology at this cell."""
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            data = await _get_json(
                client,
                FLOOD_URL,
                {
                    "latitude": lat,
                    "longitude": lon,
                    "daily": "river_discharge",
                    "start_date": FLOOD_START.isoformat(),
                    "end_date": FLOOD_END.isoformat(),
                    "cell_selection": "nearest",
                },
            )
    except Exception as exc:  # noqa: BLE001 — flood is optional vs CMIP6 core
        return RiverFloodStats(available=False, note=f"GloFAS request failed: {exc}")

    daily = data.get("daily") or {}
    series = [float(x) for x in (daily.get("river_discharge") or []) if x is not None]
    times = daily.get("time") or []
    if len(series) < 180:
        return RiverFloodStats(available=False, note="GloFAS returned too few discharge days")

    years = max(1.0, len(times) / 365.25)
    mean = statistics.fmean(series)
    if mean < 0.05:
        return RiverFloodStats(
            available=False,
            mean_m3s=round(mean, 3),
            years=round(years, 2),
            grid_lat=data.get("latitude"),
            grid_lon=data.get("longitude"),
            note="Nearest GloFAS cell has near-zero discharge (no modelled river)",
        )

    ordered = sorted(series)
    p95 = _percentile(ordered, 95)
    p99 = _percentile(ordered, 99)
    peak = max(series)
    threshold = 2.0 * mean
    days_2x = sum(1 for x in series if x >= threshold) / years
    ratio = peak / mean if mean > 0 else 0.0

    return RiverFloodStats(
        available=True,
        mean_m3s=round(mean, 2),
        p95_m3s=round(p95, 2),
        p99_m3s=round(p99, 2),
        max_m3s=round(peak, 2),
        days_above_2x_mean=round(days_2x, 2),
        peak_mean_ratio=round(ratio, 2),
        years=round(years, 2),
        grid_lat=float(data["latitude"]) if data.get("latitude") is not None else None,
        grid_lon=float(data["longitude"]) if data.get("longitude") is not None else None,
        note="GloFAS v4 river discharge (Open-Meteo Flood API)",
    )


def flood_risk_rating(
    days_above_2x_mean: float,
    peak_mean_ratio: float,
    elevation_m: float | None,
) -> str:
    score = days_above_2x_mean
    if peak_mean_ratio >= 8:
        score += 10
    elif peak_mean_ratio >= 4:
        score += 5
    if elevation_m is not None:
        if elevation_m < 10:
            score += 8
        elif elevation_m < 25:
            score += 4
    if score < 12:
        return "Low"
    if score < 28:
        return "Moderate"
    if score < 45:
        return "High"
    return "Severe"
