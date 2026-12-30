"""Place search via the Open-Meteo geocoding API (server-side, bounded timeout)."""

from __future__ import annotations

import httpx


async def search_places(url: str, q: str, count: int = 6) -> list[dict]:
    async with httpx.AsyncClient(timeout=8.0) as client:
        r = await client.get(url, params={"name": q, "count": count, "language": "en", "format": "json"})
        r.raise_for_status()
        data = r.json()
    out = []
    for item in data.get("results") or []:
        out.append(
            {
                "name": item.get("name"),
                "country": item.get("country"),
                "countryCode": item.get("country_code"),
                "admin1": item.get("admin1"),
                "latitude": item.get("latitude"),
                "longitude": item.get("longitude"),
            }
        )
    return out
