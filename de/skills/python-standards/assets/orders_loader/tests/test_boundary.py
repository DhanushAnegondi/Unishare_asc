from __future__ import annotations

import json
from decimal import Decimal

import pytest

from orders_loader.boundary import ContractError, OrderStatus, parse_page

EMAIL = "planted.person@example.com"


def item(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "order_id": "000417",
        "status": "paid",
        "amount": "19.99",
        "updated_at": "2026-11-02T09:30:00.000001+00:00",
        "seq": 3,
        "customer_email": EMAIL,
    }
    row.update(overrides)
    return row


def page(*items: dict[str, object], next_cursor: str | None = None) -> bytes:
    return json.dumps({"items": list(items), "next_cursor": next_cursor}).encode()


def test_money_from_a_json_number_keeps_every_digit() -> None:
    raw = b'{"items": [{"order_id": "1", "status": "paid", "amount": 1234567890123456.78, '
    raw += b'"updated_at": "2026-11-02T09:30:00+00:00", "seq": 1, "customer_email": "x"}], "next_cursor": null}'
    assert parse_page(raw).orders[0].amount == Decimal("1234567890123456.78")


def test_leading_zero_id_stays_text_and_a_numeric_id_is_rejected() -> None:
    parsed = parse_page(page(item(), item(order_id=417)))
    assert [o.order_id for o in parsed.orders] == ["000417"]
    assert parsed.rejects[0].errors == "order_id:string_type"


def test_unseen_vendor_status_loads_as_unknown_and_is_counted() -> None:
    parsed = parse_page(page(item(status="partially_refunded"), item(status="paid")))
    assert [(o.status, o.vendor_status) for o in parsed.orders] == [
        (OrderStatus.UNKNOWN, "partially_refunded"),
        (OrderStatus.PAID, "paid"),
    ]
    assert parsed.unknown_statuses == {"partially_refunded": 1}


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ({"updated_at": "2026-11-02T09:30:00"}, "updated_at:timezone_aware"),
        ({"amount": "19.905"}, "amount:decimal_max_places"),
        ({"seq": True}, "seq:int_type"),
    ],
    ids=["naive_time", "third_decimal", "bool_seq"],
)
def test_row_level_contract_breaks_become_rejects(override: dict[str, object], error: str) -> None:
    parsed = parse_page(page(item(**override)))
    assert parsed.orders == ()
    assert parsed.rejects[0].errors == error


def test_reject_record_holds_no_field_value() -> None:
    parsed = parse_page(page(item(amount="not money")))
    assert EMAIL not in repr(parsed.rejects)
    assert "not money" not in repr(parsed.rejects)


def test_broken_envelope_raises_a_contract_error_whose_text_holds_no_payload() -> None:
    with pytest.raises(ContractError) as caught:
        parse_page(json.dumps({"items": [item()]}).encode())
    assert "@example.com" not in str(caught.value.__cause__)
