"""Check that the figures of an answer come from the results of the tools.

It does not prove that an answer is right: a real figure may be given to the wrong category.
It does catch figures that no tool returned, which is how a language model invents metrics.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

_NUMBER = re.compile(
    r"(?<![\w.,])(?P<digits>\d+(?:[.,]\d+)*)"  # Not part of a code, such as V258.
    r"(?:\s*(?P<scale>millones|millón|mil)\b)?(?P<percent>\s*%)?"
)
_LIST_MARKER = re.compile(r"(?m)^\s*\d+[.)]\s")
_SCALES = {"mil": 1e3, "millón": 1e6, "millones": 1e6}
# "Two categories" or "the 3 products" are ways of speaking, not metrics.
_SMALL = 10


@dataclass(frozen=True)
class Figure:
    """A number as it is written, with the values that it may stand for."""

    text: str
    values: tuple[tuple[float, float], ...]  # Value, and half a unit of its last digit.

    def matches(self, known: Iterable[float]) -> bool:
        """Say whether some known value, once rounded, is written like this."""
        return any(
            abs(abs(candidate) - value) <= margin * 1.0001 + 1e-9
            for candidate in known
            for value, margin in self.values
        )


def _readings(digits: str) -> list[tuple[float, float]]:
    """Read a number written the Spanish way, or the English one if it is ambiguous."""
    readings = []
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?|\d+(,\d+)?", digits):
        whole, _, decimals = digits.replace(".", "").partition(",")
        readings.append((float(f"{whole}.{decimals or 0}"), 0.5 * 10 ** -len(decimals)))
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?|\d+\.\d+", digits):
        whole, _, decimals = digits.replace(",", "").partition(".")
        readings.append((float(f"{whole}.{decimals or 0}"), 0.5 * 10 ** -len(decimals)))
    return readings


def figures(text: str) -> list[Figure]:
    """Return the figures of a text, without list markers or small counts."""
    found = []
    for match in _NUMBER.finditer(_LIST_MARKER.sub(" ", text)):
        scale = _SCALES.get(match["scale"] or "", 1.0)
        values = tuple(
            (value * scale, margin * scale) for value, margin in _readings(match["digits"])
        )
        plain = not match["scale"] and not match["percent"] and match["digits"].isdigit()
        if values and not (plain and values[0][0] <= _SMALL):
            found.append(Figure(match[0].strip(), values))
    return found


def known_values(content: Any) -> set[float]:  # noqa: ANN401
    """Return every number inside the result of a tool, also those written in its texts."""
    if isinstance(content, bool) or content is None:
        return set()
    if isinstance(content, int | float):
        return {float(content)}
    if isinstance(content, str):
        return {value for number in _NUMBER.finditer(content)
                for value, _ in _readings(number["digits"])}  # fmt: skip
    values = content.values() if isinstance(content, dict) else content
    return set().union(*(known_values(value) for value in values))


def unverified(answer: str, known: set[float]) -> list[str]:
    """Return the figures of an answer that no known value explains, without repeating them."""
    missing = [figure.text for figure in figures(answer) if not figure.matches(known)]
    return list(dict.fromkeys(missing))
