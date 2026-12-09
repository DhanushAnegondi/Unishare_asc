"""Unit tests at the service seam (fakes, builders), contract tests for the DiscountCodes port,
and an integration test on a real SQLite file.

pytest-style (plain functions, plain assert, no fixtures), so pytest or a stdlib loop can run them.
Expected values are worked out by hand from the inputs.
"""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from checkout import (
    CheckoutService,
    Discount,
    DiscountRejected,
    InMemoryDiscountCodes,
    Line,
    Quote,
    Rejection,
    SqliteDiscountCodes,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


# Test data builders: defaults are valid; each test overrides only what it is about.

def a_line(**overrides: Any) -> Line:
    return replace(Line(sku="SKU-1", quantity=1, unit_price_cents=1000), **overrides)


def a_discount(**overrides: Any) -> Discount:
    base = Discount(code="SAVE10", percent_off=10, min_subtotal_cents=0, expires_at=NOW + timedelta(days=1))
    return replace(base, **overrides)


def service_with(*discounts: Discount, now: datetime = NOW) -> CheckoutService:
    return CheckoutService(InMemoryDiscountCodes(discounts), clock=lambda: now)


def rejected(fn: Callable[[], object]) -> DiscountRejected:
    try:
        fn()
    except DiscountRejected as exc:
        return exc
    raise AssertionError("expected DiscountRejected")


def value_error(fn: Callable[[], object]) -> str:
    try:
        fn()
    except ValueError as exc:
        return str(exc)
    raise AssertionError("expected ValueError")


CART = [a_line(quantity=2), a_line(sku="SKU-2", unit_price_cents=250)]  # 2*1000 + 250 = 2250


# Unit tests at the service seam.

def test_no_code_quote_is_the_plain_subtotal() -> None:
    assert service_with().quote(CART) == Quote(subtotal_cents=2250, discount_cents=0, total_cents=2250, code=None)


def test_percent_discount_is_taken_off_the_subtotal() -> None:
    quote = service_with(a_discount()).quote(CART, "SAVE10")
    assert (quote.subtotal_cents, quote.discount_cents, quote.total_cents, quote.code) == (2250, 225, 2025, "SAVE10")


def test_discount_rounds_down_to_whole_cents() -> None:
    quote = service_with(a_discount()).quote([a_line(unit_price_cents=999)], "SAVE10")  # 99.9 -> 99
    assert (quote.discount_cents, quote.total_cents) == (99, 900)


def test_code_is_trimmed_and_case_insensitive() -> None:
    assert service_with(a_discount()).quote(CART, "  save10 ").code == "SAVE10"


def test_unknown_code_is_rejected_with_the_code_as_typed() -> None:
    error = rejected(lambda: service_with().quote(CART, "NOPE"))
    assert (error.reason, error.code) == (Rejection.UNKNOWN, "NOPE")
    assert str(error) == "discount code 'NOPE' rejected: unknown"


def test_expired_code_is_rejected() -> None:
    expired = a_discount(expires_at=NOW - timedelta(seconds=1))
    error = rejected(lambda: service_with(expired).quote(CART, "SAVE10"))
    assert (error.reason, error.code) == (Rejection.EXPIRED, "SAVE10")


def test_code_below_minimum_subtotal_is_rejected() -> None:
    needs_more = a_discount(min_subtotal_cents=5000)
    error = rejected(lambda: service_with(needs_more).quote(CART, "SAVE10"))
    assert (error.reason, error.code) == (Rejection.BELOW_MINIMUM, "SAVE10")


def test_empty_cart_quotes_zero() -> None:
    assert service_with().quote([]).total_cents == 0


def test_line_rejects_zero_quantity_naming_the_sku() -> None:
    assert "SKU-1" in value_error(lambda: a_line(quantity=0))


# Added after the mutation run: each kills mutants that survived the tests above.

def test_code_expiring_exactly_now_is_rejected() -> None:
    """Kills `>=` -> `>` on the expiry check."""
    at_expiry = a_discount(expires_at=NOW)
    assert rejected(lambda: service_with(at_expiry).quote(CART, "SAVE10")).reason is Rejection.EXPIRED


def test_subtotal_exactly_at_minimum_gets_the_discount() -> None:
    """Kills `<` -> `<=` on the minimum-subtotal check."""
    exact = a_discount(min_subtotal_cents=2250)
    assert service_with(exact).quote(CART, "SAVE10").discount_cents == 225


def test_free_line_is_allowed() -> None:
    """Kills `< 0` -> `<= 0` and `< 1` on the price check."""
    assert service_with().quote([a_line(unit_price_cents=0)]).total_cents == 0


def test_percent_off_accepts_1_and_100_and_rejects_0_and_101() -> None:
    """Kills the four boundary mutants on 1 <= percent_off <= 100."""
    assert [a_discount(percent_off=p).percent_off for p in (1, 100)] == [1, 100]
    for bad in (0, 101):
        assert "percent_off" in value_error(lambda: a_discount(percent_off=bad)), bad


def test_naive_expiry_is_rejected() -> None:
    """No test covered this guard; the message mutant exposed it."""
    assert "timezone-aware" in value_error(lambda: a_discount(expires_at=datetime(2027, 1, 1)))


# Contract tests: every DiscountCodes adapter must pass the same checks.

class StoringCodes(Protocol):
    def add(self, discount: Discount) -> None: ...
    def find(self, code: str) -> Discount | None: ...


@contextmanager
def in_memory_codes() -> Iterator[StoringCodes]:
    yield InMemoryDiscountCodes()


@contextmanager
def sqlite_codes() -> Iterator[StoringCodes]:
    with closing(sqlite3.connect(":memory:")) as connection:
        yield SqliteDiscountCodes(connection)


ADAPTERS = {"in_memory": in_memory_codes, "sqlite": sqlite_codes}


def test_contract_unknown_code_returns_none() -> None:
    for name, make in ADAPTERS.items():
        with make() as codes:
            assert codes.find("MISSING") is None, name


def test_contract_round_trips_a_discount_with_an_aware_expiry() -> None:
    stored = a_discount(expires_at=datetime(2027, 1, 2, 3, 4, 5, 678901, tzinfo=timezone(timedelta(hours=-8))))
    for name, make in ADAPTERS.items():
        with make() as codes:
            codes.add(stored)
            found = codes.find("SAVE10")
            assert found == stored, name
            assert found is not None and found.expires_at.utcoffset() is not None, name


def test_contract_lookup_is_exact_on_the_stored_code() -> None:
    for name, make in ADAPTERS.items():
        with make() as codes:
            codes.add(a_discount())
            assert codes.find("save10") is None, name


# Integration: the service against a real SQLite database file.

def test_quote_reads_discount_from_a_sqlite_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        with closing(sqlite3.connect(Path(tmp, "shop.db"))) as connection:
            SqliteDiscountCodes(connection).add(a_discount(code="WINTER25", percent_off=25))
        with closing(sqlite3.connect(Path(tmp, "shop.db"))) as connection:
            service = CheckoutService(SqliteDiscountCodes(connection), clock=lambda: NOW)
            assert service.quote(CART, "winter25").total_cents == 1688  # 2250 - floor(562.5)
