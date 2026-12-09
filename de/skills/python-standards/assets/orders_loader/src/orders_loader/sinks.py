from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Protocol

from orders_loader.boundary import Order, OrderStatus


class OrderSink(Protocol):
    def upsert(self, orders: Sequence[Order]) -> None: ...

    def get(self, order_id: str) -> Order | None: ...


class Cursor(Protocol):
    def execute(self, sql: str, params: Sequence[Any], /) -> object: ...

    def executemany(self, sql: str, rows: Iterable[Sequence[Any]], /) -> object: ...

    def fetchone(self) -> tuple[Any, ...] | None: ...

    def close(self) -> object: ...


class Connection(Protocol):
    def cursor(self) -> Cursor: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


class InMemoryOrderSink:
    def __init__(self) -> None:
        self._rows: dict[str, Order] = {}

    def upsert(self, orders: Sequence[Order]) -> None:
        for order in orders:
            held = self._rows.get(order.order_id)
            if held is None or order.version > held.version:
                self._rows[order.order_id] = order

    def get(self, order_id: str) -> Order | None:
        return self._rows.get(order_id)


@dataclass(frozen=True, slots=True)
class Dialect:
    upsert: str
    select: str
    instant_to_db: Callable[[datetime], object]
    instant_from_db: Callable[[Any], datetime]
    amount_to_db: Callable[[Decimal], object]


def utc_text(instant: datetime) -> str:
    return instant.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def from_utc_text(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=UTC)


def utc_naive(instant: datetime) -> datetime:
    return instant.astimezone(UTC).replace(tzinfo=None)


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


SQLITE = Dialect(
    upsert=(
        "insert into orders (order_id, status, vendor_status, amount, updated_at, seq) "
        "values (?, ?, ?, ?, ?, ?) "
        "on conflict (order_id) do update set status = excluded.status, "
        "vendor_status = excluded.vendor_status, amount = excluded.amount, "
        "updated_at = excluded.updated_at, seq = excluded.seq "
        "where (excluded.updated_at, excluded.seq) > (orders.updated_at, orders.seq)"
    ),
    select="select order_id, status, vendor_status, amount, updated_at, seq from orders where order_id = ?",
    instant_to_db=utc_text,
    instant_from_db=from_utc_text,
    amount_to_db=str,
)

POSTGRES = Dialect(
    upsert=(
        "insert into orders (order_id, status, vendor_status, amount, updated_at, seq) "
        "values (%s, %s, %s, %s, %s, %s) "
        "on conflict (order_id) do update set status = excluded.status, "
        "vendor_status = excluded.vendor_status, amount = excluded.amount, "
        "updated_at = excluded.updated_at, seq = excluded.seq "
        "where (excluded.updated_at, excluded.seq) > (orders.updated_at, orders.seq)"
    ),
    select="select order_id, status, vendor_status, amount, updated_at, seq from orders where order_id = %s",
    instant_to_db=lambda instant: instant.astimezone(UTC),
    instant_from_db=as_utc,
    amount_to_db=lambda amount: amount,
)

MYSQL = Dialect(
    upsert=(
        "insert into orders (order_id, status, vendor_status, amount, updated_at, seq) "
        "values (%s, %s, %s, %s, %s, %s) as new on duplicate key update "
        "status = if((new.updated_at, new.seq) > (orders.updated_at, orders.seq), new.status, orders.status), "
        "vendor_status = if((new.updated_at, new.seq) > (orders.updated_at, orders.seq), new.vendor_status, orders.vendor_status), "
        "amount = if((new.updated_at, new.seq) > (orders.updated_at, orders.seq), new.amount, orders.amount), "
        "seq = if((new.updated_at, new.seq) > (orders.updated_at, orders.seq), new.seq, orders.seq), "
        "updated_at = if((new.updated_at, new.seq) > (orders.updated_at, orders.seq), new.updated_at, orders.updated_at)"
    ),
    select="select order_id, status, vendor_status, amount, updated_at, seq from orders where order_id = %s",
    instant_to_db=utc_naive,
    instant_from_db=as_utc,
    amount_to_db=lambda amount: amount,
)


class SqlOrderSink:
    def __init__(self, conn: Connection, dialect: Dialect) -> None:
        self._conn = conn
        self._dialect = dialect

    def upsert(self, orders: Sequence[Order]) -> None:
        rows = [
            (
                order.order_id,
                order.status.value,
                order.vendor_status,
                self._dialect.amount_to_db(order.amount),
                self._dialect.instant_to_db(order.updated_at),
                order.seq,
            )
            for order in orders
        ]
        cursor = self._conn.cursor()
        try:
            cursor.executemany(self._dialect.upsert, rows)
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cursor.close()
        self._conn.commit()

    def get(self, order_id: str) -> Order | None:
        cursor = self._conn.cursor()
        try:
            cursor.execute(self._dialect.select, (order_id,))
            row = cursor.fetchone()
        finally:
            cursor.close()
        self._conn.commit()
        if row is None:
            return None
        key, status, vendor_status, amount, updated_at, seq = row
        return Order(
            key,
            OrderStatus(status),
            vendor_status,
            Decimal(str(amount)),
            self._dialect.instant_from_db(updated_at),
            int(seq),
        )
