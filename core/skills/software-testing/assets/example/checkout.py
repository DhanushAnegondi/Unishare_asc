"""A small typed service: quote a cart with an optional discount code.

The core (CheckoutService) depends on two ports: DiscountCodes and a clock. Two adapters implement
DiscountCodes: an in-memory fake for unit tests and SQLite for the real thing.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Protocol

Clock = Callable[[], datetime]


@dataclass(frozen=True, slots=True)
class Line:
    sku: str
    quantity: int
    unit_price_cents: int

    def __post_init__(self) -> None:
        if self.quantity < 1 or self.unit_price_cents < 0:
            raise ValueError(f"line {self.sku}: quantity >= 1 and price >= 0 required")


@dataclass(frozen=True, slots=True)
class Discount:
    code: str
    percent_off: int
    min_subtotal_cents: int
    expires_at: datetime

    def __post_init__(self) -> None:
        if not 1 <= self.percent_off <= 100:
            raise ValueError(f"discount {self.code}: percent_off must be 1..100, got {self.percent_off}")
        if self.expires_at.utcoffset() is None:
            raise ValueError(f"discount {self.code}: expires_at must be timezone-aware")


@dataclass(frozen=True, slots=True)
class Quote:
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    code: str | None


class Rejection(str, Enum):
    UNKNOWN = "unknown"
    EXPIRED = "expired"
    BELOW_MINIMUM = "below_minimum"


class DiscountRejected(Exception):
    def __init__(self, code: str, reason: Rejection) -> None:
        super().__init__(f"discount code {code!r} rejected: {reason.value}")
        self.code = code
        self.reason = reason


class DiscountCodes(Protocol):
    """Port. Contract: exact match on the stored (upper-case) code; None when absent;
    expires_at comes back timezone-aware and equal to what was stored."""

    def find(self, code: str) -> Discount | None: ...


class CheckoutService:
    def __init__(self, codes: DiscountCodes, clock: Clock) -> None:
        self._codes = codes
        self._clock = clock

    def quote(self, lines: Sequence[Line], code: str | None = None) -> Quote:
        subtotal = sum(line.quantity * line.unit_price_cents for line in lines)
        if code is None:
            return Quote(subtotal, 0, subtotal, None)
        discount = self._codes.find(code.strip().upper())
        if discount is None:
            raise DiscountRejected(code, Rejection.UNKNOWN)
        if self._clock() >= discount.expires_at:
            raise DiscountRejected(code, Rejection.EXPIRED)
        if subtotal < discount.min_subtotal_cents:
            raise DiscountRejected(code, Rejection.BELOW_MINIMUM)
        discount_cents = subtotal * discount.percent_off // 100  # whole cents, rounded down
        return Quote(subtotal, discount_cents, subtotal - discount_cents, discount.code)


class InMemoryDiscountCodes:
    """Fake adapter. Held to the same contract tests as the SQLite adapter."""

    def __init__(self, discounts: Iterable[Discount] = ()) -> None:
        self._by_code = {discount.code: discount for discount in discounts}

    def add(self, discount: Discount) -> None:
        self._by_code[discount.code] = discount

    def find(self, code: str) -> Discount | None:
        return self._by_code.get(code)


class SqliteDiscountCodes:
    _SCHEMA = (
        "CREATE TABLE IF NOT EXISTS discount_codes ("
        " code TEXT PRIMARY KEY,"
        " percent_off INTEGER NOT NULL CHECK (percent_off BETWEEN 1 AND 100),"
        " min_subtotal_cents INTEGER NOT NULL,"
        " expires_at TEXT NOT NULL)"
    )

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection
        with connection:
            connection.execute(self._SCHEMA)

    def add(self, discount: Discount) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT INTO discount_codes VALUES (?, ?, ?, ?)",
                (discount.code, discount.percent_off, discount.min_subtotal_cents,
                 discount.expires_at.astimezone(timezone.utc).isoformat()),
            )

    def find(self, code: str) -> Discount | None:
        row = self._connection.execute(
            "SELECT code, percent_off, min_subtotal_cents, expires_at FROM discount_codes WHERE code = ?",
            (code,),
        ).fetchone()
        if row is None:
            return None
        return Discount(row[0], row[1], row[2], datetime.fromisoformat(row[3]))
