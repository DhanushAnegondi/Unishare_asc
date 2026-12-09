# Worked example: testing a checkout quote service, with a mutation run that found missing tests

Rule numbers refer to [SKILL.md](../SKILL.md). Shipped and runnable: `assets/example/checkout.py`, `assets/example/test_checkout.py` (stdlib-runnable) and `assets/example/test_checkout_properties.py` (needs Hypothesis). The repo test `tests/test_pattern_skills.py` runs them.

## The code under test

`CheckoutService.quote(lines, code)` sums `quantity * unit_price_cents`, then applies an optional percent discount. It depends on two ports: `DiscountCodes.find(code)` and a clock. Two adapters implement `DiscountCodes`: `InMemoryDiscountCodes` (the fake) and `SqliteDiscountCodes` (real, stdlib `sqlite3`, expiry stored as ISO-8601 text in UTC). In this scenario SQLite is the production store (an embedded kiosk app), which is the one case rule 7 allows; a Postgres or MySQL adapter would run the same contract suite on a pinned container instead, as below.

```python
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
```

## Order of layers (rules 1, 2)

| Layer | Here |
|---|---|
| Working draft | `CheckoutService` and both adapters, written before any test |
| Unit | 9 tests through the fake |
| Smoke | Not applicable: a library module with no entry point. A CLI or service would get `--help` or a health call here |
| Integration | 3 contract tests looped over both adapters, 1 service test on a SQLite file |

## Risks first (rule 3)

| Risk | Cost | Cheapest test that catches it | Layer |
|---|---|---|---|
| Discount larger than the subtotal, negative total | Money | Property: `0 <= discount <= subtotal`, `total == subtotal - discount` | Unit (property) |
| Expired or below-minimum code accepted | Money | Boundary examples at exactly the expiry instant and exactly the minimum | Unit |
| Fake and SQLite disagree (case, timezone) | Unit tests pass, production rejects every code | Contract tests run on both adapters | Contract |
| SQLite adapter loses the offset or microseconds | Codes expire at the wrong time | Contract round trip with a `-08:00`, microsecond expiry | Contract |
| Schema and wiring broken | Checkout down | Service on a real SQLite file | Integration |
| Checkout page journey | Revenue | Playwright journey | E2E: not in this example (no UI) |

## First pass of tests

Builders keep each test to the field it is about (rule 13):

```python
def a_discount(**overrides: Any) -> Discount:
    base = Discount(code="SAVE10", percent_off=10, min_subtotal_cents=0, expires_at=NOW + timedelta(days=1))
    return replace(base, **overrides)


def service_with(*discounts: Discount, now: datetime = NOW) -> CheckoutService:
    return CheckoutService(InMemoryDiscountCodes(discounts), clock=lambda: now)
```

13 tests: 9 unit tests through the fake (plain total, 10% of 2250 is 225, 99.9 rounds down to 99, trimmed lower-case code, unknown, expired a second ago, below minimum, empty cart, zero quantity), 3 contract tests looped over both adapters, 1 integration test on a SQLite file. One contract test, in full:

```python
ADAPTERS = {"in_memory": in_memory_codes, "sqlite": sqlite_codes}


def test_contract_round_trips_a_discount_with_an_aware_expiry() -> None:
    stored = a_discount(expires_at=datetime(2027, 1, 2, 3, 4, 5, 678901, tzinfo=timezone(timedelta(hours=-8))))
    for name, make in ADAPTERS.items():
        with make() as codes:
            codes.add(stored)
            found = codes.find("SAVE10")
            assert found == stored, name
            assert found is not None and found.expires_at.utcoffset() is not None, name
```

All 13 passed. Line coverage was high; that said nothing about strength (rule 11).

## Mutation run (rule 10)

mutmut 3.9.0 in a throwaway venv, project laid out as `src/checkout.py` and `tests/test_checkout.py`, config in [tool notes](tool-notes.md):

```
$ mutmut run
98/98  killed 74  survived 24
$ mutmut results
checkout.xǁCheckoutServiceǁquote__mutmut_22: survived
checkout.xǁCheckoutServiceǁquote__mutmut_27: survived
... 22 more
$ mutmut show checkout.xǁCheckoutServiceǁquote__mutmut_22
-    if self._clock() >= discount.expires_at:
+    if self._clock() > discount.expires_at:
```

Triage of all 24 survivors:

| Survivors | What they changed | Decision |
|---|---|---|
| `quote` 22 | `>=` to `>` on expiry | Missing boundary test: a code is still accepted at its expiry instant |
| `quote` 27 | `<` to `<=` on the minimum | Missing boundary test: exactly the minimum must qualify |
| `quote` 5, 6, 12 | `Quote(None, 0, ...)`, discount `None` or `1` on the no-code path | The test asserted only `total_cents`. Assert the whole `Quote` |
| `quote` 18, 23, 28; `DiscountRejected` 1, 2 | Code or message replaced by `None` | Tests checked the reason only. Assert `(reason, code)` and the message |
| `Line` 4, 5, 6 | `price < 0` to `<= 0` or `< 1`; message `None` | No test for a free line; message unchecked |
| `Discount` 2-6, 8 | Bounds `1..100` shifted; messages `None` | No boundary tests at 0, 1, 100, 101; no test that a naive expiry is rejected at all |
| `SqliteDiscountCodes` add 6, 7; find 7, 8 | SQL keywords and identifiers in other case | Equivalent: SQLite is case-insensitive for both. Recorded, not tested |
| `SqliteDiscountCodes` add 8 | `astimezone(timezone.utc)` to `astimezone(None)` | Equivalent under the contract: the instant and the offset survive the round trip. Recorded |

The new and changed tests, as shipped:

```python
def test_code_expiring_exactly_now_is_rejected() -> None:
    """Kills `>=` -> `>` on the expiry check."""
    at_expiry = a_discount(expires_at=NOW)
    assert rejected(lambda: service_with(at_expiry).quote(CART, "SAVE10")).reason is Rejection.EXPIRED


def test_subtotal_exactly_at_minimum_gets_the_discount() -> None:
    """Kills `<` -> `<=` on the minimum-subtotal check."""
    exact = a_discount(min_subtotal_cents=2250)
    assert service_with(exact).quote(CART, "SAVE10").discount_cents == 225


def test_no_code_quote_is_the_plain_subtotal() -> None:
    assert service_with().quote(CART) == Quote(subtotal_cents=2250, discount_cents=0, total_cents=2250, code=None)
```

Plus `test_free_line_is_allowed`, `test_percent_off_accepts_1_and_100_and_rejects_0_and_101`, `test_naive_expiry_is_rejected`, and `(reason, code)` and message assertions in the three rejection tests. Rerun:

```
$ mutmut run
98/98  killed 93  survived 5
$ python -m pytest -q --hypothesis-profile=ci .
21 passed in 1.60s
$ mypy --strict checkout.py test_checkout.py test_checkout_properties.py
Success: no issues found in 3 source files
```

The 5 survivors are the equivalent SQL-case and `astimezone` mutants above. Score 93/98 (95%), over the 80 gate.

`tests/test_pattern_skills.py` re-applies the expiry mutant on every run and asserts that exactly `test_code_expiring_exactly_now_is_rejected` fails.

## Property tests (rule 8)

Three properties in `test_checkout_properties.py`: the discount stays within `[0, subtotal]` and the total adds up; line order does not change the quote; 100% off makes the total zero. Hand mutation `// 100` to `// 99`:

```
E       AssertionError: assert 100 <= 99
E        +  where 100 = Quote(subtotal_cents=99, discount_cents=100, total_cents=-1, code='ANY').discount_cents
```

Hypothesis shrank it to a one-line cart of 99 cents at 100% off.

## TypeScript sidebar: a property alone is not enough

Vitest 5.1.2, fast-check 4.11.0, StrykerJS 10.1.1 on `subtotal = lines.reduce((sum, l) => sum + l.quantity * l.unitPriceCents, 0)`. With an empty-cart test and an order-independence property only, Stryker reported 2 of 4 mutants alive, among them `sum + ...` to `sum - ...`: reversing the lines does not change a wrong sum either. Score 50, under `break: 80`, exit code 1. One example test (`[2 x 1000, 1 x 250]` is 2250) took it to 4 of 4 killed. Hence rule 8's example beside each property.

## When the adapter talks to Postgres or MySQL

The contract loop stays; the factories change. `python-standards` (`references/object-design.md`) ships an `OrderRepository` port with Postgres and MySQL adapters whose contract suite ran against PostgreSQL 16.15 and MySQL 8.0.46, and caught three dialect mutants that a SQLite or DuckDB stand-in cannot express: a dropped `ON CONFLICT ... WHERE` guard, MySQL `ON DUPLICATE KEY UPDATE` assignment order, and a lost UTC conversion for `DATETIME(6)`. In CI the engines are service containers pinned to the production versions; config in [tool notes](tool-notes.md).

## What was not run

Testcontainers and Playwright (no container runtime or browser download in this environment); their config in [tool notes](tool-notes.md) is not executed. The Python code ran on 3.13 (pytest, mypy, mutmut) and 3.10 (stdlib runner); Windows and macOS were not run.
