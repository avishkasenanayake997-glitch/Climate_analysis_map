import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.services.cache import ReportCache
from app.services.open_meteo import PeriodClimate
from app.services.report_builder import HORIZONS, build_climate_report

BODY = {"latitude": 6.93, "longitude": 79.85}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "cache", ReportCache(60, 10))
    return TestClient(main.app)


def test_report_is_cached(client, monkeypatch):
    calls = []

    async def fake(lat, lon):
        calls.append((lat, lon))
        return {"results": {}}

    monkeypatch.setattr(main, "generate_report", fake)
    assert client.post("/report", json=BODY).status_code == 200
    assert client.post("/report", json=BODY).status_code == 200
    assert len(calls) == 1


def test_invalid_coordinates_are_rejected(client):
    assert client.post("/report", json={"latitude": 123, "longitude": 0}).status_code == 422


def test_provider_failure_and_timeout(client, monkeypatch):
    async def broken(lat, lon):
        raise RuntimeError("down")

    async def slow(lat, lon):
        await asyncio.sleep(5)

    monkeypatch.setattr(main, "generate_report", broken)
    assert client.post("/report", json=BODY).status_code == 502
    monkeypatch.setattr(main, "generate_report", slow)
    monkeypatch.setattr(main, "REPORT_TIMEOUT_SEC", 0.05)
    assert client.post("/report", json=BODY).status_code == 504


def test_report_covers_every_hazard_and_horizon():
    base = PeriodClimate(27, 31, 2300, 40, 2, 1, 3.6)
    hot = PeriodClimate(28.5, 33, 2500, 45, 12, 2, 6)
    r = build_climate_report(6.93, 79.85, climate={"baseline": base, "2030": hot, "2040": hot, "2050": hot}, elevation_m=5)
    hazards = r["results"]["hazards"]
    assert len(hazards) == 13
    for h in hazards.values():
        for case in ("ssp245", "ssp585"):
            assert set(h["values"][case]) == set(h["risk_matrix"][case]) == set(HORIZONS)
    assert hazards["temperature_change"]["values"]["ssp245"]["2050"] == 1.5
    assert hazards["temperature_change"]["values"]["ssp585"]["2050"] == 2.1
    assert hazards["earthquake"]["status"] == "DEGRADED"
