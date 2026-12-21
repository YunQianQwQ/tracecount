"""Concrete integer interval domain used by CFG counter analysis."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    """Closed integer interval; ``None`` denotes an unbounded endpoint."""

    lower: int | None
    upper: int | None

    @classmethod
    def exact(cls, value: int) -> Interval:
        return cls(value, value)

    @classmethod
    def unknown(cls) -> Interval:
        return cls(None, None)

    @property
    def is_exact(self) -> bool:
        return self.lower is not None and self.lower == self.upper

    @property
    def exact_value(self) -> int | None:
        return self.lower if self.is_exact else None

    def add(self, other: Interval) -> Interval:
        lower = self.lower + other.lower if self.lower is not None and other.lower is not None else None
        upper = self.upper + other.upper if self.upper is not None and other.upper is not None else None
        return Interval(lower, upper)

    def subtract(self, other: Interval) -> Interval:
        lower = self.lower - other.upper if self.lower is not None and other.upper is not None else None
        upper = self.upper - other.lower if self.upper is not None and other.lower is not None else None
        return Interval(lower, upper)

    def multiply(self, other: Interval) -> Interval:
        if None in (self.lower, self.upper, other.lower, other.upper):
            if self.is_exact and self.lower == 0 or other.is_exact and other.lower == 0:
                return Interval.exact(0)
            return Interval.unknown()
        values = [
            self.lower * other.lower,
            self.lower * other.upper,
            self.upper * other.lower,
            self.upper * other.upper,
        ]
        return Interval(min(values), max(values))

    def floor_divide(self, other: Interval) -> Interval:
        if other.lower is None or other.upper is None or other.lower <= 0 or other.lower != other.upper:
            return Interval.unknown()
        divisor = other.lower
        lower = self.lower // divisor if self.lower is not None else None
        upper = self.upper // divisor if self.upper is not None else None
        return Interval(lower, upper)

    def modulo(self, other: Interval) -> Interval:
        if other.lower is None or other.upper is None or other.lower <= 0 or other.lower != other.upper:
            return Interval.unknown()
        divisor = other.lower
        if self.is_exact:
            return Interval.exact(self.lower % divisor)
        return Interval(0, divisor - 1)

    def join(self, other: Interval) -> Interval:
        lower = min(self.lower, other.lower) if self.lower is not None and other.lower is not None else None
        upper = max(self.upper, other.upper) if self.upper is not None and other.upper is not None else None
        return Interval(lower, upper)

    def widen(self, other: Interval, thresholds: tuple[int, ...] = ()) -> Interval:
        """Widen a growing interval, optionally stopping at known numeric thresholds."""
        lower = self.lower
        upper = self.upper
        if self.lower is not None and other.lower is None:
            lower = None
        elif self.lower is not None and other.lower is not None and other.lower < self.lower:
            candidates = [value for value in thresholds if value <= other.lower]
            lower = max(candidates) if candidates else None
        elif self.lower is None:
            lower = None
        if self.upper is not None and other.upper is None:
            upper = None
        elif self.upper is not None and other.upper is not None and other.upper > self.upper:
            candidates = [value for value in thresholds if value >= other.upper]
            upper = min(candidates) if candidates else None
        elif self.upper is None:
            upper = None
        return Interval(lower, upper)

    def narrow(self, other: Interval) -> Interval:
        """Narrow an unbounded endpoint using a finite post-fixpoint candidate."""
        lower = other.lower if self.lower is None else self.lower
        upper = other.upper if self.upper is None else self.upper
        return Interval(lower, upper)

    def intersect(self, other: Interval) -> Interval | None:
        if self.lower is None:
            lower = other.lower
        elif other.lower is None:
            lower = self.lower
        else:
            lower = max(self.lower, other.lower)
        if self.upper is None:
            upper = other.upper
        elif other.upper is None:
            upper = self.upper
        else:
            upper = min(self.upper, other.upper)
        if lower is not None and upper is not None and lower > upper:
            return None
        return Interval(lower, upper)

    def compare(self, operation: str, other: Interval) -> bool | None:
        if operation == "<":
            if self.upper is not None and other.lower is not None and self.upper < other.lower:
                return True
            if self.lower is not None and other.upper is not None and self.lower >= other.upper:
                return False
        elif operation == "<=":
            if self.upper is not None and other.lower is not None and self.upper <= other.lower:
                return True
            if self.lower is not None and other.upper is not None and self.lower > other.upper:
                return False
        elif operation == ">":
            return other.compare("<", self)
        elif operation == ">=":
            return other.compare("<=", self)
        elif operation == "==":
            if self.is_exact and other.is_exact:
                return self.lower == other.lower
            if (
                self.upper is not None and other.lower is not None and self.upper < other.lower
            ) or (
                other.upper is not None and self.lower is not None and other.upper < self.lower
            ):
                return False
        elif operation == "!=":
            equal = self.compare("==", other)
            return not equal if equal is not None else None
        return None

    def truth(self) -> bool | None:
        if self.is_exact:
            return self.lower != 0
        if (self.lower is not None and self.lower > 0) or (self.upper is not None and self.upper < 0):
            return True
        if self.lower == self.upper == 0:
            return False
        return None

    def __str__(self) -> str:
        if self.is_exact:
            return str(self.lower)
        lower = str(self.lower) if self.lower is not None else "-inf"
        upper = str(self.upper) if self.upper is not None else "+inf"
        return f"{lower}..{upper}"
