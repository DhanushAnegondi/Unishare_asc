from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from orders_loader.boundary import Order, OrderStatus
from orders_loader.sinks import OrderSink

T0 = datetime(2026, 11, 2, 9, 30, 0, 123456, tzinfo=UTC)


def order(
    key: str, amount: str, at: datetime, seq: int, status: OrderStatus = OrderStatus.PAID
) -> Order:
    return Order(key, status, status.value, Decimal(amount), at, seq)


def test_newer_version_replaces_older(sink: OrderSink) -> None:
    sink.upsert([order("A-1", "10.00", T0, 1)])
    sink.upsert([order("A-1", "12.50", T0 + timedelta(seconds=1), 1)])
    assert sink.get("A-1") == order("A-1", "12.50", T0 + timedelta(seconds=1), 1)


def test_replayed_older_page_never_overwrites_newer(sink: OrderSink) -> None:
    sink.upsert([order("A-1", "12.50", T0 + timedelta(seconds=1), 1)])
    sink.upsert([order("A-1", "10.00", T0, 1)])
    assert sink.get("A-1") == order("A-1", "12.50", T0 + timedelta(seconds=1), 1)


def test_equal_timestamps_resolve_by_sequence_in_either_arrival_order(sink: OrderSink) -> None:
    sink.upsert([order("A-1", "10.00", T0, 7), order("A-1", "11.00", T0, 8)])
    sink.upsert([order("B-1", "11.00", T0, 8), order("B-1", "10.00", T0, 7)])
    assert sink.get("A-1") == order("A-1", "11.00", T0, 8)
    assert sink.get("B-1") == order("B-1", "11.00", T0, 8)


def test_same_key_twice_in_one_batch_keeps_the_newest(sink: OrderSink) -> None:
    sink.upsert([order("A-1", "12.50", T0 + timedelta(seconds=1), 1), order("A-1", "10.00", T0, 1)])
    assert sink.get("A-1") == order("A-1", "12.50", T0 + timedelta(seconds=1), 1)


def test_amount_and_instant_round_trip_exactly(sink: OrderSink) -> None:
    pacific = datetime(2026, 11, 1, 23, 59, 59, 999999, tzinfo=timezone(timedelta(hours=-8)))
    sink.upsert([order("000417", "1234567890123456.78", pacific, 0, OrderStatus.UNKNOWN)])
    stored = sink.get("000417")
    assert stored is not None
    assert stored.amount == Decimal("1234567890123456.78")
    assert stored.updated_at == datetime(2026, 11, 2, 7, 59, 59, 999999, tzinfo=UTC)
    assert stored.status is OrderStatus.UNKNOWN


def test_missing_key_reads_as_none(sink: OrderSink) -> None:
    assert sink.get("nope") is None


def test_upsert_is_committed_for_other_sessions(
    writer_and_reader: tuple[OrderSink, Callable[[], int]],
) -> None:
    sink, committed_rows = writer_and_reader
    sink.upsert([order("A-1", "10.00", T0, 1)])
    assert committed_rows() == 1
