import argparse
import statistics
import sys
import tempfile
import time
from pathlib import Path

import duckdb

HISTORY_DAYS = 90
FIRST_DAY = "2026-08-01"
LOOKBACK_MINUTES = 60
COLUMNS = "order_id, customer_id, order_date, amount_cents, status, updated_at, row_version"
FACT = f"SELECT {COLUMNS} FROM orders WHERE status <> 'failed'"


def seed(con, rows):
    con.execute(f"""
        CREATE TABLE orders AS
        SELECT i AS order_id,
               (hash(i, 'customer') % 50000)::INTEGER AS customer_id,
               (DATE '{FIRST_DAY}' + (i * {HISTORY_DAYS} // {rows})::INTEGER) AS order_date,
               (100 + hash(i, 'amount') % 100000)::BIGINT AS amount_cents,
               'placed' AS status,
               (DATE '{FIRST_DAY}' + (i * {HISTORY_DAYS} // {rows})::INTEGER)::TIMESTAMP
                   + to_seconds((hash(i, 'second') % 86400)::BIGINT) AS updated_at,
               1::BIGINT AS row_version
        FROM range({rows}) AS t(i)""")


def apply_day(con, n, rows_per_day, first_new_id):
    d = f"(DATE '{FIRST_DAY}' + {HISTORY_DAYS + n})"
    con.execute(f"""
        UPDATE orders SET
            status = CASE WHEN hash(order_id, {n}, 'failed') % 25 = 0 THEN 'failed' ELSE 'shipped' END,
            amount_cents = amount_cents + 1,
            row_version = row_version + 1,
            updated_at = CASE WHEN hash(order_id, {n}, 'late') % 10 = 0
                              THEN {d}::TIMESTAMP - to_seconds((60 + hash(order_id, {n}, 's') % 1200)::BIGINT)
                              ELSE {d}::TIMESTAMP + to_seconds((hash(order_id, {n}, 's') % 86400)::BIGINT) END
        WHERE order_date BETWEEN {d} - 5 AND {d} - 1 AND hash(order_id, {n}, 'update') % 1000 < 20""")
    con.execute(f"DELETE FROM orders WHERE order_date BETWEEN {d} - 5 AND {d} - 1"
                f" AND hash(order_id, {n}, 'delete') % 1000 < 3")
    con.execute(f"""
        INSERT INTO orders
        SELECT {first_new_id} + i, (hash({first_new_id} + i, 'customer') % 50000)::INTEGER, {d},
               (100 + hash({first_new_id} + i, 'amount') % 100000)::BIGINT, 'placed',
               {d}::TIMESTAMP + to_seconds((hash({first_new_id} + i, 'second') % 86400)::BIGINT), 1
        FROM range({rows_per_day}) AS t(i)""")
    return d


def rebuild(con, table):
    con.execute(f"CREATE OR REPLACE TABLE {table} AS {FACT}")


def increment_after_max(con):
    con.execute("CREATE OR REPLACE TEMP TABLE changed AS"
                " SELECT * FROM orders WHERE updated_at > (SELECT max(updated_at) FROM fct_after_max)")
    con.execute("DELETE FROM fct_after_max WHERE order_id IN (SELECT order_id FROM changed)")
    con.execute(f"INSERT INTO fct_after_max SELECT {COLUMNS} FROM changed WHERE status <> 'failed'")


def increment_guarded(con, d):
    con.execute(f"CREATE OR REPLACE TEMP TABLE changed AS SELECT * FROM orders"
                f" WHERE updated_at >= {d}::TIMESTAMP - INTERVAL {LOOKBACK_MINUTES} MINUTE"
                f" AND updated_at < ({d} + 1)::TIMESTAMP")
    con.execute("DELETE FROM fct_guarded WHERE order_id IN (SELECT order_id FROM changed)")
    con.execute(f"INSERT INTO fct_guarded SELECT {COLUMNS} FROM changed WHERE status <> 'failed'")
    con.execute("DELETE FROM fct_guarded f WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.order_id = f.order_id)")


def timed(con, fn, *args):
    started = time.perf_counter()
    fn(con, *args)
    con.execute("CHECKPOINT")
    return time.perf_counter() - started


def diff(con, table):
    extra = con.execute(f"SELECT count(*) FROM (SELECT * FROM {table} EXCEPT ALL SELECT * FROM fct_rebuild)").fetchone()[0]
    missing = con.execute(f"SELECT count(*) FROM (SELECT * FROM fct_rebuild EXCEPT ALL SELECT * FROM {table})").fetchone()[0]
    deleted = con.execute(f"SELECT count(*) FROM {table} f WHERE NOT EXISTS"
                          " (SELECT 1 FROM orders o WHERE o.order_id = f.order_id)").fetchone()[0]
    stale = con.execute(f"SELECT count(*) FROM {table} f JOIN orders o USING (order_id)"
                        " WHERE f.row_version < o.row_version").fetchone()[0]
    return extra, missing, deleted, stale


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=3_000_000)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        con = duckdb.connect(str(Path(tmp) / "job.duckdb"))
        try:
            return run(con, args)
        finally:
            con.close()


def run(con, args):
    con.execute(f"SET threads = {args.threads}")
    seed(con, args.rows)
    for table in ("fct_rebuild", "fct_after_max", "fct_guarded"):
        rebuild(con, table)
    seconds = {"rebuild": [], "after_max": [], "guarded": []}
    for n in range(args.days):
        per_day = args.rows // HISTORY_DAYS
        d = apply_day(con, n, per_day, args.rows + n * per_day)
        con.execute("CHECKPOINT")
        seconds["rebuild"].append(timed(con, rebuild, "fct_rebuild"))
        seconds["after_max"].append(timed(con, increment_after_max))
        seconds["guarded"].append(timed(con, increment_guarded, d))
    source_rows = con.execute("SELECT count(*) FROM orders").fetchone()[0]
    print(f"source rows {source_rows}, days applied {args.days}, threads {args.threads}")
    print("| arm | median s | max s | rows | extra | missing | deleted ids present | older version |")
    print("|---|---|---|---|---|---|---|---|")
    results = {}
    for arm, table in (("rebuild", "fct_rebuild"), ("after_max", "fct_after_max"), ("guarded", "fct_guarded")):
        rows = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        results[arm] = diff(con, table)
        print(f"| {arm} | {statistics.median(seconds[arm]):.3f} | {max(seconds[arm]):.3f} | {rows} | "
              + " | ".join(str(v) for v in results[arm]) + " |")
    if any(results["guarded"]):
        print("guarded increment diverged from the rebuild")
        return 1
    if not any(results["after_max"]):
        print("the after-max increment matched the rebuild: the changes exercised no trap")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
