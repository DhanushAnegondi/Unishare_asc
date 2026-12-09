from __future__ import annotations

import sys
from datetime import date, timedelta

import duckdb

FIRST, LAST = date(2026, 10, 15), date(2026, 11, 28)
TODAY = LAST + timedelta(days=1)
CLOSED_MONTH_END = date(2026, 10, 31)
VICTIM = "o000"
LOOKBACK_DAYS = 3
AMOUNT = {"v1": "round(o.amount_local / r.rate, 2)", "v2": "round(o.amount_local * r.rate, 2)"}

SCHEMA = """
CREATE TABLE orders (day DATE, order_id VARCHAR, currency VARCHAR, amount_local DECIMAL(18, 2));
CREATE TABLE fx (day DATE, currency VARCHAR, rate DECIMAL(10, 6));
CREATE TABLE fct_orders (day DATE, order_id VARCHAR, amount_usd DECIMAL(18, 2), code_version VARCHAR, load_seq BIGINT);
CREATE TABLE daily_rollup (day DATE PRIMARY KEY, orders BIGINT, amount_usd DECIMAL(18, 2), source_load_seq BIGINT);
CREATE SEQUENCE load_seq START 1;
"""


def days(first: date = FIRST, last: date = LAST) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(SCHEMA)
    for n, day in enumerate(days()):
        con.executemany("INSERT INTO fx VALUES (?, ?, ?)",
                        [(day, "EUR", 1.05 + n / 1000), (day, "GBP", 1.25 + n / 2000), (day, "USD", 1)])
        con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?)",
                        [(day, f"o{n:02d}{k}", ("EUR", "GBP", "USD")[k % 3], 10 + 7 * k + n) for k in range(6)])
    return con


def load_fct(con: duckdb.DuckDBPyConnection, day: date, version: str) -> int:
    (seq,) = con.execute("SELECT nextval('load_seq')").fetchone()
    con.execute("BEGIN")
    con.execute("DELETE FROM fct_orders WHERE day = ?", [day])
    con.execute(f"INSERT INTO fct_orders SELECT o.day, o.order_id, {AMOUNT[version]}, ?, ? FROM orders AS o "
                "JOIN fx AS r USING (day, currency) WHERE o.day = ?", [version, seq, day])
    con.execute("COMMIT")
    return seq


def upsert_rollup(con: duckdb.DuckDBPyConnection, picked: list[date]) -> list[date]:
    for day in picked:
        con.execute("DELETE FROM daily_rollup WHERE day = ?", [day])
        con.execute("INSERT INTO daily_rollup SELECT day, count(*), sum(amount_usd), max(load_seq) FROM fct_orders "
                    "WHERE day = ? GROUP BY day", [day])
    return picked


def rollup_by_day_watermark(con: duckdb.DuckDBPyConnection) -> list[date]:
    picked = con.execute("SELECT DISTINCT day FROM fct_orders WHERE day > "
                         "(SELECT coalesce(max(day), DATE '1900-01-01') FROM daily_rollup) ORDER BY day").fetchall()
    return upsert_rollup(con, [d for (d,) in picked])


def rollup_by_load_watermark(con: duckdb.DuckDBPyConnection) -> list[date]:
    picked = con.execute("SELECT f.day FROM fct_orders AS f LEFT JOIN daily_rollup AS r USING (day) GROUP BY f.day "
                         "HAVING max(f.load_seq) > coalesce(max(r.source_load_seq), -1) ORDER BY f.day").fetchall()
    return upsert_rollup(con, [d for (d,) in picked])


def nightly(con: duckdb.DuckDBPyConnection, today: date, deployed: str) -> list[date]:
    reloaded = days(today - timedelta(days=LOOKBACK_DAYS), today - timedelta(days=1))
    for day in reloaded:
        load_fct(con, day, deployed)
    return reloaded


def wrong_days(con: duckdb.DuckDBPyConnection) -> list[date]:
    rows = con.execute(f"""
        SELECT f.day FROM fct_orders AS f JOIN orders AS o USING (day, order_id) JOIN fx AS r USING (day, currency)
        GROUP BY f.day HAVING bool_or(f.amount_usd <> {AMOUNT['v2']}) ORDER BY f.day""").fetchall()
    return [d for (d,) in rows]


def versions_per_day(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    rows = con.execute("SELECT string_agg(DISTINCT code_version, '+' ORDER BY code_version), count(DISTINCT day) "
                       "FROM fct_orders GROUP BY day ORDER BY 1").fetchall()
    totals: dict[str, int] = {}
    for versions, _ in rows:
        totals[versions] = totals.get(versions, 0) + 1
    return totals


def stale_rollup_days(con: duckdb.DuckDBPyConnection) -> list[date]:
    rows = con.execute("""
        WITH truth AS (SELECT day, count(*) AS orders, sum(amount_usd) AS amount_usd FROM fct_orders GROUP BY day)
        SELECT t.day FROM truth AS t LEFT JOIN daily_rollup AS r USING (day)
        WHERE r.day IS NULL OR r.orders <> t.orders OR r.amount_usd <> t.amount_usd ORDER BY t.day""").fetchall()
    return [d for (d,) in rows]


def closed_period_corrections(con: duckdb.DuckDBPyConnection, exported: dict[date, object]) -> list[tuple[date, object]]:
    current = dict(con.execute("SELECT day, amount_usd FROM daily_rollup WHERE day <= ?", [CLOSED_MONTH_END]).fetchall())
    return [(day, current[day] - sent) for day, sent in sorted(exported.items()) if current[day] != sent]


def carry_forward(con: duckdb.DuckDBPyConnection, order: list[date]) -> None:
    con.execute("CREATE TABLE IF NOT EXISTS running_total (day DATE PRIMARY KEY, total DECIMAL(18, 2))")
    for day in order:
        con.execute("DELETE FROM running_total WHERE day = ?", [day])
        con.execute("INSERT INTO running_total SELECT ?, coalesce((SELECT total FROM running_total WHERE day = ?), 0) "
                    "+ (SELECT sum(amount_usd) FROM fct_orders WHERE day = ?)", [day, day - timedelta(days=1), day])


def wrong_running_totals(con: duckdb.DuckDBPyConnection) -> int:
    (wrong,) = con.execute("""
        SELECT count(*) FROM running_total AS t JOIN (SELECT day, sum(sum(amount_usd)) OVER (ORDER BY day) AS total
        FROM fct_orders GROUP BY day) AS truth USING (day) WHERE t.total <> truth.total""").fetchone()
    return wrong


def history(con: duckdb.DuckDBPyConnection) -> None:
    for day in days():
        load_fct(con, day, "v1")
        rollup_by_day_watermark(con)


def backfill(con: duckdb.DuckDBPyConnection, version: str) -> list[date]:
    done = []
    for day in sorted(days(), reverse=True):
        load_fct(con, day, version)
        done.append(day)
    return done


def versions_seen(con: duckdb.DuckDBPyConnection) -> int:
    (seen,) = con.execute("SELECT count(DISTINCT code_version) FROM fct_orders").fetchone()
    return seen


def backfill_watched(con: duckdb.DuckDBPyConnection, version: str, shadow: bool) -> int:
    worst = versions_seen(con)
    if not shadow:
        for day in sorted(days(), reverse=True):
            load_fct(con, day, version)
            worst = max(worst, versions_seen(con))
        return worst
    (seq,) = con.execute("SELECT nextval('load_seq')").fetchone()
    con.execute(f"CREATE TABLE fct_shadow AS SELECT o.day, o.order_id, {AMOUNT[version]} AS amount_usd, ? AS code_version, "
                "? AS load_seq FROM orders AS o JOIN fx AS r USING (day, currency)", [version, seq])
    worst = max(worst, versions_seen(con))
    con.execute("BEGIN")
    con.execute("DELETE FROM fct_orders")
    con.execute("INSERT INTO fct_orders SELECT * FROM fct_shadow")
    con.execute("COMMIT")
    con.execute("DROP TABLE fct_shadow")
    return max(worst, versions_seen(con))


def erase(con: duckdb.DuckDBPyConnection, order_id: str, from_raw: bool) -> None:
    con.execute("DELETE FROM fct_orders WHERE order_id = ?", [order_id])
    if from_raw:
        con.execute("DELETE FROM orders WHERE order_id = ?", [order_id])


def replayed_copies(con: duckdb.DuckDBPyConnection, order_id: str) -> int:
    for replay_day in days():
        load_fct(con, replay_day, "v2")
    (copies,) = con.execute("SELECT count(*) FROM fct_orders WHERE order_id = ?", [order_id]).fetchone()
    return copies


def main() -> int:
    con = connect()
    history(con)
    exported = dict(con.execute("SELECT day, amount_usd FROM daily_rollup WHERE day <= ?", [CLOSED_MONTH_END]).fetchall())
    assert len(wrong_days(con)) == 45
    backfill(con, "v2")
    assert wrong_days(con) == []
    assert nightly(con, TODAY, "v1") == days(date(2026, 11, 26))
    lost = wrong_days(con)
    assert lost == days(date(2026, 11, 26)), lost
    assert versions_per_day(con) == {"v1": 3, "v2": 42}, versions_per_day(con)
    print(f"backfill v2 then live run on v1: {len(lost)} days back on the old code, {lost[0]} to {lost[-1]}")

    con = connect()
    history(con)
    backfill(con, "v2")
    nightly(con, TODAY, "v2")
    assert wrong_days(con) == [] and versions_per_day(con) == {"v2": 45}
    assert rollup_by_day_watermark(con) == []
    stale = stale_rollup_days(con)
    assert len(stale) == 45, len(stale)
    print(f"fix deployed first: 0 wrong days, one code version; rollup on a day watermark re-read 0 days, {len(stale)} stale")
    picked = rollup_by_load_watermark(con)
    assert len(picked) == 45 and stale_rollup_days(con) == []
    assert rollup_by_load_watermark(con) == []
    corrections = closed_period_corrections(con, exported)
    assert len(corrections) == 17 and all(day <= CLOSED_MONTH_END for day, _ in corrections)
    total = sum(delta for _, delta in corrections)
    print(f"rollup on a load watermark re-read {len(picked)} days, 0 stale; October correction: {len(corrections)} days, "
          f"net {total:+} USD against the sent file")

    con = connect()
    history(con)
    carry_forward(con, days())
    backfill(con, "v2")
    carry_forward(con, sorted(days(), reverse=True))
    newest_first = wrong_running_totals(con)
    carry_forward(con, days())
    oldest_first = wrong_running_totals(con)
    assert (newest_first, oldest_first) == (44, 0), (newest_first, oldest_first)
    print(f"running total rebuilt newest first: {newest_first} of 45 days wrong; oldest first: {oldest_first}")

    con = connect()
    history(con)
    in_place = backfill_watched(con, "v2", shadow=False)
    assert versions_per_day(con) == {"v2": 45}
    con = connect()
    history(con)
    swapped = backfill_watched(con, "v2", shadow=True)
    assert versions_per_day(con) == {"v2": 45} and con.execute("SELECT count(*) FROM fct_orders").fetchone() == (270,)
    assert (in_place, swapped) == (2, 1), (in_place, swapped)
    print(f"a reader during the 45-day restatement saw up to {in_place} code versions in place and {swapped} with shadow and swap")

    con = connect()
    history(con)
    erase(con, VICTIM, from_raw=False)
    assert replayed_copies(con, VICTIM) == 1
    con = connect()
    history(con)
    erase(con, VICTIM, from_raw=True)
    assert replayed_copies(con, VICTIM) == 0
    print(f"replay from raw after an erasure: {VICTIM} is back when only the fact was erased, absent when raw was erased first")
    return 0


if __name__ == "__main__":
    sys.exit(main())
