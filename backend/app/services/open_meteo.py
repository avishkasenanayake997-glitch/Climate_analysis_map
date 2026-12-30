"""Fetch real climate / elevation inputs from Open-Meteo (no hash synthesis)."""

from __future__ import annotations

import asyncio
import statistics
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

CLIMATE_URL = "https://climate-api.open-meteo.com/v1/climate"
ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
# HighResMIP daily series available through ~2050 on Open-Meteo free climate API.
MODEL = "EC_Earth3P_HR"

PERIODS = {
    "baseline": (date(1991, 1, 1), date(2020, 12, 31)),
    "2030": (date(2021, 1, 1), date(2040, 12, 31)),
    "2040": (date(2031, 1, 1), date(2050, 12, 31)),
    "2050": (date(2041, 1, 1), date(2050, 12, 31)),
}

# Fetch windows kept under Open-Meteo practical limits (model ends Dec 2050).
FETCH_WINDOWS = [
    (date(1991, 1, 1), date(2020, 12, 31)),
    (date(2021, 1, 1), date(2050, 12, 31)),
]


@dataclass
class PeriodClimate:
    tas_mean: float
    tasmax_mean: float
    precip_annual_mm: float
    precip_p99_mm: float
    hot_days: float
    dry_months: float
    wet_extreme_days: float


async def _get_json(client: httpx.AsyncClient, url: str, params: dict[str, Any], *, retries: int = 4) -> dict[str, Any]:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = await client.get(url, params=params)
            if r.status_code == 429:
                await asyncio.sleep(2 ** attempt + 1)
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001 — retry transient network / HTTP errors
            last = exc
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Open-Meteo request failed after retries: {last}") from last


async def fetch_elevation(lat: float, lon: float) -> float | None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        data = await _get_json(client, ELEVATION_URL, {"latitude": lat, "longitude": lon})
        elev = (data.get("elevation") or [None])[0]
        return float(elev) if elev is not None else None


def _merge_daily(chunks: list[dict[str, Any]]) -> dict[str, list]:
    merged: dict[str, list] = {"time": []}
    keys: set[str] = set()
    for chunk in chunks:
        keys.update(k for k in chunk.keys() if k != "time")
    for k in keys:
        merged[k] = []
    seen: set[str] = set()
    for chunk in chunks:
        times = chunk.get("time") or []
        for i, t in enumerate(times):
            if t in seen:
                continue
            seen.add(t)
            merged["time"].append(t)
            for k in keys:
                series = chunk.get(k) or []
                merged[k].append(series[i] if i < len(series) else None)
    return merged


def _slice_daily(daily: dict[str, Any], start: date, end: date) -> dict[str, list]:
    times = daily.get("time") or []
    out: dict[str, list] = {"time": []}
    keys = [k for k in daily.keys() if k != "time"]
    for k in keys:
        out[k] = []
    for i, t in enumerate(times):
        d = date.fromisoformat(t)
        if start <= d <= end:
            out["time"].append(t)
            for k in keys:
                series = daily.get(k) or []
                out[k].append(series[i] if i < len(series) else None)
    return out


def _summarize(daily: dict[str, Any], *, baseline_p99: float | None = None) -> PeriodClimate:
    tmean = [x for x in (daily.get("temperature_2m_mean") or []) if x is not None]
    tmax = [x for x in (daily.get("temperature_2m_max") or []) if x is not None]
    precip = [x for x in (daily.get("precipitation_sum") or []) if x is not None]
    times = daily.get("time") or []

    if not tmean or not precip:
        raise RuntimeError("Open-Meteo returned empty climate series for this location/period")

    years = max(1.0, len(times) / 365.25)
    tas_mean = statistics.fmean(tmean)
    tasmax_mean = statistics.fmean(tmax) if tmax else tas_mean + 3.0
    precip_annual = sum(precip) / years

    hot_thresh = max(35.0, tasmax_mean)
    hot_days = sum(1 for x in tmax if x >= hot_thresh) / years if tmax else 0.0

    monthly: dict[str, float] = {}
    for i, day in enumerate(times):
        if i >= len(precip):
            break
        key = day[:7]
        monthly[key] = monthly.get(key, 0.0) + float(precip[i])
    dry_months = sum(1 for v in monthly.values() if v < 30.0) / max(1.0, years)

    sorted_p = sorted(precip)
    p99 = sorted_p[int(0.99 * (len(sorted_p) - 1))] if sorted_p else 20.0
    thresh = baseline_p99 if baseline_p99 is not None else p99
    wet_extreme = sum(1 for x in precip if x >= thresh) / years

    return PeriodClimate(
        tas_mean=tas_mean,
        tasmax_mean=tasmax_mean,
        precip_annual_mm=precip_annual,
        precip_p99_mm=p99,
        hot_days=hot_days,
        dry_months=dry_months,
        wet_extreme_days=wet_extreme,
    )


async def fetch_climate_bundle(lat: float, lon: float) -> dict[str, PeriodClimate]:
    """Pull CMIP6/HighResMIP daily climate in two windows, then summarize horizons."""
    params_base = {
        "latitude": lat,
        "longitude": lon,
        "models": MODEL,
        "daily": "temperature_2m_mean,temperature_2m_max,precipitation_sum",
    }
    chunks: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=180.0) as client:
        for start, end in FETCH_WINDOWS:
            payload = await _get_json(
                client,
                CLIMATE_URL,
                {
                    **params_base,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                },
            )
            daily = payload.get("daily") or {}
            if not daily.get("time"):
                raise RuntimeError(f"Open-Meteo climate response missing daily series for {start}–{end}")
            chunks.append(daily)
            # soft pacing for free-tier minutely limits
            await asyncio.sleep(1.0)

    daily_all = _merge_daily(chunks)
    baseline_slice = _slice_daily(daily_all, *PERIODS["baseline"])
    baseline = _summarize(baseline_slice)
    out: dict[str, PeriodClimate] = {"baseline": baseline}
    for key in ("2030", "2040", "2050"):
        sl = _slice_daily(daily_all, *PERIODS[key])
        out[key] = _summarize(sl, baseline_p99=baseline.precip_p99_mm)
    return out
