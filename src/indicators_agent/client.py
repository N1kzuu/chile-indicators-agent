"""Small client for mindicador.cl, which republishes Banco Central de Chile data."""

import asyncio
import json
import os
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from time import monotonic
from zoneinfo import ZoneInfo

import httpx

BASE_URL = "https://mindicador.cl/api"
CHILE = ZoneInfo("America/Santiago")


class DataUnavailable(Exception):
    """The source could not provide the data. The message is safe to show."""


@dataclass(frozen=True, order=True)
class Point:
    day: date
    value: float


def default_cache_dir() -> Path:
    return Path(
        os.environ.get("INDICATORS_CACHE_DIR") or Path.home() / ".cache" / "chile-indicators"
    )


class MindicadorClient:
    """Reads mindicador.cl and keeps a copy of every good response on disk.

    The API is free and sometimes goes down. Past years never change, so they are read
    from disk once saved. Current data is always requested, and the saved copy is only
    used if the source fails. Every value keeps its own date, so an old copy still tells
    the truth about how old it is.
    """

    def __init__(
        self,
        http: httpx.AsyncClient | None = None,
        cache_dir: Path | None = None,
        ttl: float = 900,
        retries: int = 2,
    ):
        self._http = http or httpx.AsyncClient(timeout=8, follow_redirects=True)
        self._cache_dir = cache_dir or default_cache_dir()
        self._ttl = ttl
        self._retries = retries
        self._memory: dict[str, tuple[float, list[Point]]] = {}

    async def aclose(self) -> None:
        await self._http.aclose()

    async def recent(self, code: str) -> list[Point]:
        """The latest published values, oldest first."""
        return await self._series(code)

    async def year(self, code: str, year: int) -> list[Point]:
        """Every value published for a year, oldest first. Empty if there are none."""
        path = f"{code}/{year}"
        if year < datetime.now(CHILE).year and (saved := self._load(path)):
            return saved
        return await self._series(path)

    async def _series(self, path: str) -> list[Point]:
        cached = self._memory.get(path)
        if cached and monotonic() - cached[0] < self._ttl:
            return cached[1]
        try:
            points = _parse(await self._get(path))
        except DataUnavailable:
            points = self._load(path)
            if not points:
                raise
        else:
            self._save(path, points)
        self._memory[path] = (monotonic(), points)
        return points

    def _file(self, path: str) -> Path:
        return self._cache_dir / f"{path.replace('/', '-')}.json"

    def _load(self, path: str) -> list[Point]:
        try:
            saved = json.loads(self._file(path).read_text())
            return [Point(date.fromisoformat(day), value) for day, value in saved]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, path: str, points: list[Point]) -> None:
        if not points:
            return
        with suppress(OSError):  # a read-only disk must not break the answer
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            temporary = self._file(path).with_suffix(f".{os.getpid()}.tmp")
            temporary.write_text(json.dumps([[p.day.isoformat(), p.value] for p in points]))
            temporary.replace(self._file(path))

    async def _get(self, path: str) -> dict:
        for attempt in range(self._retries + 1):
            if attempt:
                await asyncio.sleep(0.5 * 2 ** (attempt - 1))
            try:
                response = await self._http.get(f"{BASE_URL}/{path}")
                if response.status_code >= 500 or response.status_code == 429:
                    continue
                response.raise_for_status()
                return response.json()
            except httpx.TransportError:
                continue
            except (httpx.HTTPStatusError, ValueError) as error:
                raise DataUnavailable(f"mindicador.cl rejected the request for {path}.") from error
        raise DataUnavailable("mindicador.cl is not responding. Try again later.")


def _parse(payload: dict) -> list[Point]:
    try:
        return sorted(
            Point(_chile_day(item["fecha"]), float(item["valor"])) for item in payload["serie"]
        )
    except (KeyError, TypeError, ValueError) as error:
        raise DataUnavailable("mindicador.cl returned data in an unexpected format.") from error


def _chile_day(timestamp: str) -> date:
    # Timestamps are midnight in Chile written in UTC, e.g. 2026-12-24T03:00:00.000Z.
    return datetime.fromisoformat(timestamp).astimezone(CHILE).date()
