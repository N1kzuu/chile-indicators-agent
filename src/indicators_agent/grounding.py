"""Check that every figure in an answer comes from a tool result.

This is ordinary code instead of a second model call: it is free, instant and gives
the same verdict every time. It proves a figure exists in the evidence, not that the
sentence around it is right. The evals cover that part.
"""

import json
import re
from collections.abc import Iterable
from datetime import date

_MONTHS = (
    "enero|febrero|marzo|abril|mayo|junio|julio|agosto|sep?tiembre|octubre|noviembre|diciembre|"
    "january|february|march|april|may|june|july|august|september|october|november|december"
)
_DATES = re.compile(
    rf"\b\d{{4}}-\d{{2}}(?:-\d{{2}})?\b"
    rf"|\b\d{{1,2}}[/-]\d{{1,2}}[/-]\d{{4}}\b"
    rf"|\b\d{{1,2}}(?:º|°)?\s+(?:de\s+)?(?:{_MONTHS})\b(?:,?\s+(?:de\s+|del\s+)?\d{{4}}\b)?"
    rf"|\b(?:{_MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?:,?\s+\d{{4}}\b)?"
    rf"|\b(?:{_MONTHS})\s+(?:de\s+|del\s+)?\d{{4}}\b",
    re.IGNORECASE,
)
_LIST_MARKERS = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def unsupported_figures(answer: str, question: str, evidence: Iterable[str]) -> list[str]:
    """Return the figures in `answer` that appear in neither the question nor the evidence."""
    known, years = _evidence_numbers(evidence)
    known += [value for text in _figures(question) for value, _ in _readings(text)]
    years |= {int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", question)}
    return [
        text
        for text in _figures(answer)
        if not (text.isdigit() and int(text) in years)
        and not any(_matches(reading, known) for reading in _readings(text))
    ]


def contains_figure(answer: str, expected: float) -> bool:
    """True if the answer states a figure, rounded or not."""
    return any(_matches(r, [abs(expected)]) for text in _figures(answer) for r in _readings(text))


def has_figures(answer: str) -> bool:
    return bool(_figures(answer))


def _figures(text: str) -> list[str]:
    return _NUMBER.findall(_LIST_MARKERS.sub(" ", _DATES.sub(" ", text)))


def _readings(text: str) -> list[tuple[float, int]]:
    """Possible (value, decimals) for a figure in Chilean (1.234,5) or English (1,234.5) style."""
    readings = []
    for thousands, decimal in ((".", ","), (",", ".")):
        t, d = re.escape(thousands), re.escape(decimal)
        if re.fullmatch(rf"(?:\d{{1,3}}(?:{t}\d{{3}})+|\d+)(?:{d}\d+)?", text):
            whole, _, fraction = text.replace(thousands, "").partition(decimal)
            readings.append((float(f"{whole}.{fraction or 0}"), len(fraction)))
    return readings


def _matches(reading: tuple[float, int], known: list[float]) -> bool:
    """True if the figure is a known value, possibly rounded to the decimals shown."""
    value, decimals = reading
    tolerance = 0.5 * 10**-decimals + 1e-9
    return any(abs(value - k) <= tolerance for k in known)


def _evidence_numbers(evidence: Iterable[str]) -> tuple[list[float], set[int]]:
    numbers: list[float] = []
    years: set[int] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for item in node.values():
                walk(item)
        elif isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, int | float) and not isinstance(node, bool):
            numbers.append(abs(float(node)))
        elif isinstance(node, str):
            years.update(int(y) for y in re.findall(r"\b((?:19|20)\d{2})-\d{2}\b", node))

    for text in evidence:
        try:
            walk(json.loads(text))
        except ValueError:
            walk(text)
    years.add(date.today().year)
    return numbers, years
