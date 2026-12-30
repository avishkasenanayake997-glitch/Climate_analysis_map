"""Instrumental seismicity screening from the USGS earthquake catalog (no API key)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import httpx

from .open_meteo import _get_json

USGS_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
CATALOG_START = "1970-01-01"


@dataclass
class EarthquakeStats:
    available: bool
    m45_count_100km: int = 0
    m45_rate_100km: float = 0.0
    m5_count_100km: int = 0
    m6_count_100km: int = 0
    m6_count_300km: int = 0
    max_magnitude: float = 0.0
    nearest_km: float | None = None
    nearest_label: str = ""
    catalog_years: float = 0.0
    note: str = ""


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _event_point(feature: dict[str, Any]) -> tuple[float, float] | None:
    coords = ((feature.get("geometry") or {}).get("coordinates")) or []
    if len(coords) < 2:
        return None
    lon, lat = float(coords[0]), float(coords[1])
    return lat, lon


async def fetch_earthquakes(lat: float, lon: float) -> EarthquakeStats:
    """M≥4.5 events within 300 km since 1970 — standard screening catalog."""
    try:
        async with httpx.AsyncClient(
            timeout=45.0,
            headers={"User-Agent": "climate-risk-map/1.0"},
        ) as client:
            data = await _get_json(
                client,
                USGS_URL,
                {
                    "format": "geojson",
                    "latitude": lat,
                    "longitude": lon,
                    "maxradiuskm": 300,
                    "minmagnitude": 4.5,
                    "starttime": CATALOG_START,
                    "orderby": "time",
                    "limit": 20000,
                },
            )
    except Exception as exc:  # noqa: BLE001
        return EarthquakeStats(available=False, note=f"USGS catalog request failed: {exc}")

    features = data.get("features") or []
    now = datetime.now(timezone.utc)
    start = datetime(1970, 1, 1, tzinfo=timezone.utc)
    years = max(1.0, (now - start).days / 365.25)

    m45_100 = 0
    m5_100 = 0
    m6_100 = 0
    m6_300 = 0
    max_mag = 0.0
    nearest_km: float | None = None
    nearest_label = ""

    for feat in features:
        props = feat.get("properties") or {}
        mag = props.get("mag")
        if mag is None:
            continue
        mag_f = float(mag)
        point = _event_point(feat)
        if point is None:
            continue
        dist = _haversine_km(lat, lon, point[0], point[1])
        if mag_f > max_mag:
            max_mag = mag_f
        if nearest_km is None or dist < nearest_km:
            nearest_km = round(dist, 1)
            place = str(props.get("place") or "unknown")
            nearest_label = f"M{mag_f:.1f} · {place} ({dist:.0f} km)"
        if dist <= 300 and mag_f >= 6.0:
            m6_300 += 1
        if dist <= 100:
            m45_100 += 1
            if mag_f >= 5.0:
                m5_100 += 1
            if mag_f >= 6.0:
                m6_100 += 1

    rate = m45_100 / years
    return EarthquakeStats(
        available=True,
        m45_count_100km=m45_100,
        m45_rate_100km=round(rate, 3),
        m5_count_100km=m5_100,
        m6_count_100km=m6_100,
        m6_count_300km=m6_300,
        max_magnitude=round(max_mag, 2),
        nearest_km=nearest_km,
        nearest_label=nearest_label,
        catalog_years=round(years, 1),
        note="USGS ANSS Comprehensive Earthquake Catalog (ComCat), M≥4.5 since 1970",
    )


def earthquake_risk_rating(stats: EarthquakeStats) -> str:
    if not stats.available:
        return "Low"
    near = stats.nearest_km if stats.nearest_km is not None else 9999.0
    if stats.max_magnitude >= 7.0 and near <= 100:
        return "Severe"
    if stats.m6_count_100km >= 1 or stats.m45_rate_100km >= 0.4:
        return "High"
    if stats.m5_count_100km >= 1 or stats.m6_count_300km >= 1 or stats.m45_rate_100km >= 0.08:
        return "Moderate"
    return "Low"
