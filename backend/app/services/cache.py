"""Small in-process TTL + LRU cache for ClimateReports keyed by rounded coordinates."""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Any, Awaitable, Callable


class ReportCache:
    def __init__(self, ttl_sec: int, max_entries: int) -> None:
        self.ttl = ttl_sec
        self.max = max_entries
        self._data: OrderedDict[tuple[float, float], tuple[float, Any]] = OrderedDict()
        self._locks: dict[tuple[float, float], asyncio.Lock] = {}
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(lat: float, lon: float) -> tuple[float, float]:
        return (round(lat, 3), round(lon, 3))

    async def get_or_compute(self, lat: float, lon: float, compute: Callable[[], Awaitable[Any]]) -> tuple[Any, bool]:
        k = self.key(lat, lon)
        hit = self._data.get(k)
        if hit and hit[0] > time.monotonic():
            self._data.move_to_end(k)
            self.hits += 1
            return hit[1], True
        lock = self._locks.setdefault(k, asyncio.Lock())
        async with lock:  # coalesce concurrent requests for the same location
            hit = self._data.get(k)
            if hit and hit[0] > time.monotonic():
                self.hits += 1
                return hit[1], True
            self.misses += 1
            value = await compute()
            self._data[k] = (time.monotonic() + self.ttl, value)
            self._data.move_to_end(k)
            while len(self._data) > self.max:
                self._data.popitem(last=False)
        self._locks.pop(k, None)
        return value, False
