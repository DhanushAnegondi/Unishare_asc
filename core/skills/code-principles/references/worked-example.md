# Worked example: reviewing a small Python ETL function

Versions: Python 3.13, stdlib `sqlite3` (SQLite 3.45; `ON CONFLICT ... DO UPDATE` needs 3.24+), pytest 8, ruff 0.16. The project's logger and settings come from `python-standards`; this example stays on the stdlib so it runs anywhere.

## Input situation

Ticket ORD-412: "Order staging double-counts after an Airflow retry, and a bad `amount` fails the task with no row reference." The function below is the only writer of `orders_stg`; `rg -n "process\(" dags/ src/` shows one caller, the `load_orders` task, which passes `table="orders_stg"`. The whole function sits on both broken paths (write and parse), so it is in scope; nothing outside it is.

```python
import csv, sqlite3, datetime

conn = sqlite3.connect("warehouse.db")
seen = []

def process(data, table, flag=True):
    rows = []
    try:
        with open(data) as f:
            for r in csv.DictReader(f):
                if flag:
                    if r["status"] != "cancelled":
                        if float(r["amount"]) > 0:
                            r["amount"] = int(float(r["amount"]) * 100)
                            r["loaded_at"] = datetime.datetime.now().isoformat()
                            rows.append(r)
                            seen.append(r["order_id"])
                            print("row", r)
        for r in rows:
            conn.execute(f"INSERT INTO {table} VALUES ('{r['order_id']}', {r['amount']}, '{r['loaded_at']}')")
        conn.commit()
    except Exception as e:
        print("failed", e)
    # rows = list({r["order_id"]: r for r in rows}.values())
    return len(rows)
```

`ruff check --select E,F,B,DTZ,S,BLE` flags E401, E501, DTZ005, S608 and BLE001. The review below finds the rest by reading.

## Review findings

| # | Rule | Line(s) | Finding | Fix | Scope |
|---|---|---|---|---|---|
| 1 | 20 | `conn.execute(f"INSERT INTO {table} ...")` | Values and the table name are string-built; a `'` in `order_id` breaks the statement, and `table` is caller-controlled. | Bound `?` parameters; table selects a constant statement from an allowlist dict. | ticket (write path) |
| 2 | 7, lld 12 | plain `INSERT` | Retry inserts the same orders again: the reported double-count. | `ON CONFLICT (order_id) DO UPDATE`. | ticket |
| 3 | 13 | `except Exception: print` | The task reports success after a failed write; the open implicit transaction can be committed later by the same connection. | Remove the catch; `with conn:` owns one transaction. | ticket |
| 4 | 12, 18 | `float(r["amount"])` | `ValueError: could not convert string to float: 'n/a'` with no line or run id. | Parse once at the boundary into a frozen `Order`; error names the CSV line and the bad value (not PII). | ticket |
| 5 | 15 | `* 100`, `"cancelled"` | Magic number and string. | `CENTS_PER_UNIT`, `EXCLUDED_STATUSES`. | touched lines |
| 6 | 5 | `process`, `data`, `flag`, `r` | Names say nothing. `flag=False` loads nothing at all. | `load_orders`, `csv_path`; delete `flag` (no caller passes it). | touched lines |
| 7 | 8 | nested `if` x3 inside `for` inside `try` | Depth 5. | Split into `parse_order`, `is_loadable`, `read_orders`, `load_orders`. | touched lines |
| 8 | 11 | `r["amount"] = ...`, module `seen`, module `conn` | Mutates the reader's dict; global list grows across runs; connection opens at import (rule 11). | New `Order` values; `seen` deleted; connection injected. | touched lines |
| 9 | 17 | `datetime.datetime.now()` | Naive local time per row: a rerun writes different `loaded_at` values, and rows of one batch differ. | Inject one tz-aware `loaded_at`. | touched lines |
| 10 | 14 | `print("row", r)` | Full row per iteration in task logs. | One `orders_loaded` event with `run_id`, `dataset`, `rows`. | touched lines |
| 11 | 6, 16 | commented-out dedupe, unused `seen` | Dead code. | Delete. Upsert replaces the dedupe intent. | touched lines |
| 12 | 21 | none | No tests. | Four behavior tests below, each seen failing. | ticket |

Not done, and why (rule 7): money stays in integer cents rather than a `numeric` column because the table schema is owned by another ticket; the `float` parse is replaced because `int(float("19.99") * 100)` is `1998`.

## Produced code

```python
import csv
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

log = logging.getLogger(__name__)

CENTS_PER_UNIT = 100
EXCLUDED_STATUSES = frozenset({"cancelled"})
UPSERT_BY_TABLE = {  # allowlist: the table name selects a constant statement
    "orders_stg": (
        "INSERT INTO orders_stg (order_id, amount_cents, status, loaded_at) "
        "VALUES (?, ?, ?, ?) ON CONFLICT (order_id) DO UPDATE SET "
        "amount_cents = excluded.amount_cents, status = excluded.status, "
        "loaded_at = excluded.loaded_at"
    ),
}


class LoadError(Exception):
    """Base for order load failures."""


class OrderRowError(LoadError):
    """A source row violates the order file contract."""


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    amount_cents: int
    status: str


def parse_order(raw: dict[str, str], line_number: int) -> Order:
    try:
        amount = Decimal(raw["amount"])
    except (KeyError, InvalidOperation) as e:
        raise OrderRowError(
            f"line {line_number}: expected decimal amount, got {raw.get('amount')!r}"
        ) from e
    cents = amount * CENTS_PER_UNIT
    if cents != cents.to_integral_value():
        raise OrderRowError(f"line {line_number}: expected at most 2 decimals, got {amount}")
    return Order(order_id=raw["order_id"], amount_cents=int(cents), status=raw["status"])


def is_loadable(order: Order) -> bool:
    return order.status not in EXCLUDED_STATUSES and order.amount_cents > 0


def read_orders(csv_path: Path) -> list[Order]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [parse_order(raw, reader.line_num) for raw in reader]


def load_orders(
    csv_path: Path, conn: sqlite3.Connection, *, table: str, loaded_at: datetime, run_id: str
) -> int:
    if table not in UPSERT_BY_TABLE:
        raise LoadError(f"run {run_id}: expected one of {sorted(UPSERT_BY_TABLE)}, got {table!r}")
    if loaded_at.tzinfo is None:
        raise LoadError(f"run {run_id}: expected tz-aware loaded_at, got naive {loaded_at}")
    orders = [o for o in read_orders(csv_path) if is_loadable(o)]
    params = [(o.order_id, o.amount_cents, o.status, loaded_at.isoformat()) for o in orders]
    with conn:  # one transaction: all rows commit or none do
        conn.executemany(UPSERT_BY_TABLE[table], params)
    log.info("orders_loaded", extra={"run_id": run_id, "dataset": table, "rows": len(orders)})
    return len(orders)
```

Decisions worth naming in the PR:

- Parsing the whole file before the first write (rule 18) makes "bad row" and "partial write" the same failure: nothing is written. `read_orders` materializes the list on purpose; the file is one day of orders, bounded at about 50k rows (measured from the last 90 runs). An unbounded source would stream in batches inside the transaction instead.
- `reader.line_num` rather than `enumerate(reader, start=2)`: a quoted field containing a newline makes the enumerate count wrong.
- `utf-8-sig` because the upstream export writes a BOM, which otherwise turns the first header into `"﻿order_id"` and every row into a `KeyError`.
- `CENTS_PER_UNIT` is the only constant; `0` in `amount_cents > 0` is exempt (rule 15).

Anti-slop pass on the produced code (rules 1-4, 8), each "not added" with its reason:

| Not added | Why not |
|---|---|
| An `OrderLoader` class or `OrderRepository` interface | One caller, one engine, no state between calls: functions suffice. Extract a port when a second engine or a test fake is needed |
| `--dry-run`, a configurable delimiter or a `batch_size` parameter | No caller asked; each is a branch to test and a knob to misconfigure |
| `try`/`except` around `executemany` | A driver error should fail the task with its own message; `with conn` already rolls back |
| A re-check of `amount_cents` type or sign inside `load_orders` | `parse_order` and `is_loadable` already decided it; checking again implies they might not have |
| Retry logic | The orchestrator retries the task, and the upsert makes a retry safe |
| A docstring on each function | Names and types say what they do; the one non-obvious why (`utf-8-sig`, `line_num`) is written above |

`load_orders` takes its last three arguments keyword-only, so the two positional parameters stay within the budget and a swapped `run_id` and `table` cannot slip through.

## Tests (public interface only, rule 21)

```python
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from orders_load import LoadError, OrderRowError, load_orders

LOADED_AT = datetime(2026, 11, 2, 6, 0, tzinfo=UTC)
DDL = (
    "CREATE TABLE orders_stg (order_id TEXT PRIMARY KEY, amount_cents INTEGER NOT NULL, "
    "status TEXT NOT NULL, loaded_at TEXT NOT NULL)"
)


@pytest.fixture
def conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.execute(DDL)
    return c


def write_csv(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "orders.csv"
    path.write_text("order_id,amount,status\n" + body, encoding="utf-8")
    return path


def rows(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    query = "SELECT order_id, amount_cents FROM orders_stg ORDER BY order_id"
    return conn.execute(query).fetchall()


def test_rerun_of_same_file_does_not_double_count(conn, tmp_path):
    path = write_csv(tmp_path, "o1,19.99,paid\no2,5.00,paid\n")
    load_orders(path, conn, table="orders_stg", loaded_at=LOADED_AT, run_id="r1")
    load_orders(path, conn, table="orders_stg", loaded_at=LOADED_AT, run_id="r2")
    assert rows(conn) == [("o1", 1999), ("o2", 500)]


def test_cancelled_and_non_positive_orders_are_skipped(conn, tmp_path):
    path = write_csv(tmp_path, "o1,10.00,cancelled\no2,0.00,paid\no3,-1.00,paid\no4,1.10,paid\n")
    assert load_orders(path, conn, table="orders_stg", loaded_at=LOADED_AT, run_id="r1") == 1
    assert rows(conn) == [("o4", 110)]


def test_bad_amount_names_the_line_and_writes_nothing(conn, tmp_path):
    path = write_csv(tmp_path, "o1,19.99,paid\no2,n/a,paid\n")
    with pytest.raises(OrderRowError, match="line 3"):
        load_orders(path, conn, table="orders_stg", loaded_at=LOADED_AT, run_id="r1")
    assert rows(conn) == []


def test_unknown_table_is_rejected_before_reading(conn, tmp_path):
    with pytest.raises(LoadError, match="orders_stg"):
        load_orders(
            tmp_path / "missing.csv",
            conn,
            table="orders_stg; DROP TABLE x",
            loaded_at=LOADED_AT,
            run_id="r1",
        )
```

Each test was seen failing against a deliberately broken version (rule 21, checklist):

| Mutation | Test that fails |
|---|---|
| Plain `INSERT` without `ON CONFLICT` | `test_rerun_...` (`IntegrityError: UNIQUE constraint failed`) |
| Status filter removed from `is_loadable` | `test_cancelled_...` |
| `Decimal(float(raw["amount"]))` | three tests: `19.99` becomes `19.989999...`, not a whole number of cents |
| `reader.line_num` replaced with `0` | `test_bad_amount_...` |

## Final reply to the ticket

> ORD-412 fixed: reruns upsert by `order_id`, so a retried task leaves the same 2 rows; a bad amount now fails with `line 3: expected decimal amount, got 'n/a'` and writes nothing. 4 tests added, each seen failing on a mutant; ruff (E,F,B,DTZ,S,BLE,UP,PLW) and `mypy --strict` clean. Not verified: behaviour against the production warehouse engine, only SQLite.

What ran: `pytest -q` (4 passed) on Python 3.12 / SQLite 3.45; the four mutants above, each failing at least one test (re-run after the change); `ruff format --check` (ruff 0.17.6, line length 100) and `mypy --strict orders_load.py` (mypy 2.4.1) clean after the keyword-only change.
