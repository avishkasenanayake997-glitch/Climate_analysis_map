"""Climate risk API: latitude/longitude in, hazard report out. No login, no database."""

from __future__ import annotations

import asyncio
import logging

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from .services.cache import ReportCache
from .services.geocode import search_places
from .services.report_builder import generate_report

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
REPORT_TIMEOUT_SEC = 75.0

logger = logging.getLogger("impact-map")
app = FastAPI(title="Impact Map API")
cache = ReportCache(ttl_sec=6 * 3600, max_entries=2000)


class ReportRequest(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/report")
async def report(body: ReportRequest):
    async def compute():
        return await asyncio.wait_for(generate_report(body.latitude, body.longitude), timeout=REPORT_TIMEOUT_SEC)

    try:
        result, _cached = await cache.get_or_compute(body.latitude, body.longitude, compute)
    except asyncio.TimeoutError:
        raise HTTPException(504, "The climate data providers did not respond in time. Try again in a few minutes.")
    except Exception as exc:  # noqa: BLE001
        logger.warning("report failed: %s", exc)
        raise HTTPException(502, "Live climate data is unavailable right now. Try again in a few minutes.")
    return result


@app.get("/places")
async def places(q: str = Query(min_length=2, max_length=120)):
    try:
        return {"items": await search_places(GEOCODE_URL, q)}
    except Exception as exc:  # noqa: BLE001
        logger.warning("place search failed: %s", exc)
        raise HTTPException(502, "Place search is unavailable. Enter coordinates instead.")
