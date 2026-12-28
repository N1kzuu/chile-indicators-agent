"""The calculations behind the tools. Plain code, so results are exact and testable."""

from collections.abc import Callable, Iterable
from datetime import date, datetime
from math import isfinite, prod

from . import catalog
from .catalog import Indicator, Kind
from .client import CHILE, DataUnavailable, IndicatorClient, Point


def today_in_chile() -> date:
    return datetime.now(CHILE).date()


class IndicatorService:
    def __init__(self, client: IndicatorClient, today: Callable[[], date] = today_in_chile):
        self._client = client
        self._today = today

    async def value(self, code: str, on: str | None = None) -> dict:
        """The value in force on a date, or today's."""
        indicator = catalog.get(code)
        day = self._parse(on) if on else self._today()
        point = await self._in_force(indicator, day)
        return self._describe(indicator, point, day)

    async def change(self, code: str, start: str, end: str | None = None) -> dict:
        """How much an indicator moved between two dates."""
        indicator = catalog.get(code)
        first = self._parse(start)
        last = self._parse(end) if end else self._today()
        if first >= last:
            raise ValueError("The start date must be before the end date.")
        if indicator.kind is Kind.MONTHLY_INFLATION:
            return await self._accumulated(indicator, first, last)

        a, b = await self._in_force(indicator, first), await self._in_force(indicator, last)
        result = {
            "start": self._describe(indicator, a, first),
            "end": self._describe(indicator, b, last),
        }
        if indicator.kind is Kind.RATE:
            return result | {"change_percentage_points": round(b.value - a.value, 4)}
        return result | {
            "change": round(b.value - a.value, 4),
            "change_percent": round((b.value / a.value - 1) * 100, 4),
        }

    async def convert(self, amount: float, source: str, target: str, on: str | None = None) -> dict:
        """Convert between CLP, UF, UTM, US dollars and euros."""
        if not isfinite(amount) or amount < 0:
            raise ValueError("The amount must be zero or a positive number.")
        day = self._parse(on) if on else self._today()
        from_rate, from_info = await self._clp_rate(source, day)
        to_rate, to_info = await self._clp_rate(target, day)
        return {
            "amount": amount,
            "from": source.lower(),
            "to": target.lower(),
            "result": round(amount * from_rate / to_rate, 4),
            "rates_used": [info for info in (from_info, to_info) if info],
        }

    async def _clp_rate(self, code: str, day: date) -> tuple[float, dict | None]:
        if code.strip().lower() == "clp":
            return 1.0, None
        indicator = catalog.get(code)
        if not indicator.convertible:
            raise ValueError(f"'{indicator.code}' is not a currency or unit of account.")
        point = await self._in_force(indicator, day)
        return point.value, self._describe(indicator, point, day)

    async def _in_force(self, indicator: Indicator, day: date) -> Point:
        """Last value published on or before a day. Markets close on weekends and holidays."""
        if day == self._today():
            points = await self._client.recent(indicator.code)
        else:
            points = await self._client.year(indicator.code, day.year)
        candidates = [p for p in points if p.day <= day]
        if not candidates and day.year > indicator.first_year:
            candidates = await self._client.year(indicator.code, day.year - 1)
            candidates = [p for p in candidates if p.day <= day]
        if not candidates:
            raise DataUnavailable(f"There is no {indicator.name} value for {day}.")
        return candidates[-1]

    async def _accumulated(self, indicator: Indicator, first: date, last: date) -> dict:
        """Compound monthly changes from the month after `first` through the month of `last`."""
        if last.year - first.year > 30:
            raise ValueError("Accumulated inflation is limited to 30 years per query.")
        start, end = (first.year, first.month), (last.year, last.month)
        months: dict[tuple[int, int], Point] = {}
        for year in range(first.year, last.year + 1):
            for point in await self._client.year(indicator.code, year):
                key = (point.day.year, point.day.month)
                if start < key <= end:
                    months[key] = point
        expected = (end[0] - start[0]) * 12 + end[1] - start[1]
        if not expected:
            raise ValueError("Inflation is monthly, so the dates must be in different months.")
        if not months:
            raise DataUnavailable(f"There is no {indicator.name} data for that period.")
        result = {
            "indicator": indicator.code,
            "name": indicator.name,
            "first_month": "{}-{:02}".format(*min(months)),
            "last_month": "{}-{:02}".format(*max(months)),
            "months_included": len(months),
            "accumulated_percent": round(
                (prod(1 + p.value / 100 for p in months.values()) - 1) * 100, 4
            ),
            "source": _source(months.values()),
        }
        if len(months) < expected:
            result["warning"] = (
                f"Incomplete: the source has {len(months)} of the {expected} months requested."
            )
        return result

    def _describe(self, indicator: Indicator, point: Point, asked: date) -> dict:
        result = {
            "indicator": indicator.code,
            "name": indicator.name,
            "value": point.value,
            "unit": indicator.unit,
            "date": point.day.isoformat(),
            "source": _source([point]),
        }
        if (asked - point.day).days > indicator.max_age_days:
            result["warning"] = (
                f"Stale: the last value the source has is from {point.day}, "
                f"but {asked} was requested. Do not present it as current."
            )
        return result

    def _parse(self, text: str) -> date:
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise ValueError(f"'{text}' is not a valid date. Use YYYY-MM-DD.") from None
        if day > self._today():
            raise ValueError(f"{day} is in the future. This service does not make forecasts.")
        return day


def _source(points: Iterable[Point]) -> str:
    return f"Banco Central de Chile, via {' and '.join(sorted({p.source for p in points}))}"
