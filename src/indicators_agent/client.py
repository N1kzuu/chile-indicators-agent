"""Client for two free APIs that republish Banco Central de Chile data.

findic.cl and mindicador.cl share the same paths and almost the same format, so the
second one covers for the first when it is down.
"""

import asyncio
import json
import logging
import os
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from time import monotonic
from zoneinfo import ZoneInfo

import httpx

SOURCES = ("findic.cl", "mindicador.cl")
CHILE = ZoneInfo("America/Santiago")

logger = logging.getLogger(__name__)


class DataUnavailable(Exception):
    """The source could not provide the data. The message is safe to show."""


@dataclass(frozen=True, order=True)
class Point:
    day: date
    value: float
    source: str = field(default=SOURCES[0], compare=False)


def default_cache_dir() -> Path:
    return Path(
        os.environ.get("INDICATORS_CACHE_DIR") or Path.home() / ".cache" / "chile-indicators"
    )


class IndicatorClient:
    """Tries each source in order and keeps a copy of every good response on disk.

    Closed years never change, so they are read from disk once saved. Current data is
    always requested, and the saved copy is only used if every source fails. Each value
    keeps its date and source, so an old copy still tells the truth about its age.
    """

    def __init__(
        self,
        http: httpx.AsyncClient | None = None,
        cache_dir: Path | None = None,
        ttl: float = 900,
        retries: int = 1,
    ):
        self._http = http or httpx.AsyncClient(timeout=6, follow_redirects=True)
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
        if _is_closed(year) and (saved := self._load(path)):
            return saved
        return await self._series(path)

    async def _series(self, path: str) -> list[Point]:
        cached = self._memory.get(path)
        if cached and monotonic() - cached[0] < self._ttl:
            return cached[1]
        try:
            points = await self._fetch(path)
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
            return [Point(date.fromisoformat(day), value, source) for day, value, source in saved]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, path: str, points: list[Point]) -> None:
        if not points:
            return
        with suppress(OSError):  # a read-only disk must not break the answer
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            temporary = self._file(path).with_suffix(f".{os.getpid()}.tmp")
            temporary.write_text(
                json.dumps([[p.day.isoformat(), p.value, p.source] for p in points])
            )
            temporary.replace(self._file(path))

    async def _fetch(self, path: str) -> list[Point]:
        for source in SOURCES:
            try:
                return _parse(await self._get(source, path), source)
            except DataUnavailable as error:
                logger.warning("%s", error)
        raise DataUnavailable("The data sources are not responding. Try again later.")

    async def _get(self, source: str, path: str) -> dict:
        for attempt in range(self._retries + 1):
            if attempt:
                await asyncio.sleep(0.5)
            try:
                response = await self._http.get(f"https://{source}/api/{path}")
                if response.status_code >= 500 or response.status_code == 429:
                    continue
                response.raise_for_status()
                return response.json()
            except httpx.TransportError:
                continue
            except (httpx.HTTPStatusError, ValueError) as error:
                raise DataUnavailable(f"{source} rejected the request for {path}.") from error
        raise DataUnavailable(f"{source} is not responding.")


def _is_closed(year: int) -> bool:
    """Monthly figures for December are published weeks later, so allow until April."""
    return datetime.now(CHILE).date() >= date(year + 1, 4, 1)


def _parse(payload: dict, source: str) -> list[Point]:
    try:
        return sorted(
            Point(_chile_day(item["fecha"]), float(item["valor"]), source)
            for item in payload["serie"]
        )
    except (KeyError, TypeError, ValueError) as error:
        raise DataUnavailable(f"{source} returned data in an unexpected format.") from error


def _chile_day(text: str) -> date:
    """findic.cl sends a plain date. mindicador.cl sends midnight in Chile written in UTC."""
    if len(text) == 10:
        return date.fromisoformat(text)
    return datetime.fromisoformat(text).astimezone(CHILE).date()
