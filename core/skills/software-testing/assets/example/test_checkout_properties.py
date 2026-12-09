"""Property-based tests for CheckoutService.quote. Needs Hypothesis (pip install hypothesis)."""

from __future__ import annotations

import random
from datetime import timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from checkout import CheckoutService, Discount, InMemoryDiscountCodes, Line
from test_checkout import NOW

settings.register_profile("ci", max_examples=200, deadline=None, derandomize=True, database=None)

lines = st.lists(
    st.builds(Line, sku=st.text(min_size=1, max_size=8), quantity=st.integers(1, 50),
              unit_price_cents=st.integers(0, 1_000_000)),
    max_size=20,
)
discounts = st.builds(Discount, code=st.just("ANY"), percent_off=st.integers(1, 100),
                      min_subtotal_cents=st.just(0), expires_at=st.just(NOW + timedelta(days=1)))


def service(*known: Discount) -> CheckoutService:
    return CheckoutService(InMemoryDiscountCodes(known), clock=lambda: NOW)


@given(lines, discounts)
def test_discount_is_between_zero_and_subtotal_and_total_adds_up(cart: list[Line], discount: Discount) -> None:
    quote = service(discount).quote(cart, "any")
    assert 0 <= quote.discount_cents <= quote.subtotal_cents
    assert quote.total_cents == quote.subtotal_cents - quote.discount_cents


@given(lines, st.randoms(use_true_random=False))
def test_line_order_does_not_change_the_quote(cart: list[Line], rng: random.Random) -> None:
    shuffled = list(cart)
    rng.shuffle(shuffled)
    assert service().quote(shuffled) == service().quote(cart)


@given(lines)
def test_full_discount_makes_the_total_zero(cart: list[Line]) -> None:
    free = Discount("FREE", 100, 0, NOW + timedelta(days=1))
    assert service(free).quote(cart, "FREE").total_cents == 0
