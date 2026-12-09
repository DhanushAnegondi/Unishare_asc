from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError


class OrderStatus(StrEnum):
    PLACED = "placed"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"
    UNKNOWN = "unknown"


VENDOR_STATUS = {
    status.value: status for status in OrderStatus if status is not OrderStatus.UNKNOWN
}


class ContractError(Exception):
    pass


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    order_id: str = Field(min_length=1)
    status: str
    amount: Decimal = Field(max_digits=18, decimal_places=2)
    updated_at: AwareDatetime
    seq: int = Field(strict=True, ge=0)
    customer_email: str


class PageIn(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)

    items: list[dict[str, Any]]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    status: OrderStatus
    vendor_status: str
    amount: Decimal
    updated_at: datetime
    seq: int

    @property
    def version(self) -> tuple[datetime, int]:
        return (self.updated_at, self.seq)


@dataclass(frozen=True, slots=True)
class Reject:
    index: int
    errors: str


@dataclass(frozen=True, slots=True)
class Page:
    orders: tuple[Order, ...]
    rejects: tuple[Reject, ...]
    next_cursor: str | None
    unknown_statuses: Counter[str] = field(default_factory=Counter)


def error_types(exc: ValidationError) -> str:
    return ",".join(f"{'.'.join(map(str, error['loc']))}:{error['type']}" for error in exc.errors())


def parse_page(raw: bytes) -> Page:
    try:
        envelope = PageIn.model_validate(json.loads(raw, parse_float=Decimal))
    except (ValueError, ValidationError) as exc:
        raise ContractError("page envelope does not match the contract") from exc
    orders: list[Order] = []
    rejects: list[Reject] = []
    unknown: Counter[str] = Counter()
    for index, item in enumerate(envelope.items):
        try:
            row = OrderIn.model_validate(item)
        except ValidationError as exc:
            rejects.append(Reject(index, error_types(exc)))
            continue
        status = VENDOR_STATUS.get(row.status, OrderStatus.UNKNOWN)
        if status is OrderStatus.UNKNOWN:
            unknown[row.status] += 1
        orders.append(
            Order(
                row.order_id,
                status,
                row.status,
                row.amount,
                row.updated_at.astimezone(UTC),
                row.seq,
            )
        )
    return Page(tuple(orders), tuple(rejects), envelope.next_cursor, unknown)
