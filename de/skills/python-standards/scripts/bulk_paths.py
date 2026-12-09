from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlparse

COLUMNS = "order_id, status, vendor_status, amount, updated_at, seq"
PG_DDL = (
    "create table orders (order_id text primary key, status text not null, vendor_status text not null, "
    "amount numeric(18,2) not null, updated_at timestamptz not null, seq bigint not null)"
)
MYSQL_DDL = (
    "create table orders (order_id varchar(64) primary key, status varchar(32) not null, "
    "vendor_status varchar(64) not null, amount decimal(18,2) not null, updated_at datetime(6) not null, "
    "seq bigint not null)"
)
MYSQL_STAGE_DDL = MYSQL_DDL.replace("create table orders", "create temporary table stage").replace(
    " primary key", ""
)
PG_SET = (
    "on conflict (order_id) do update set status = excluded.status, vendor_status = excluded.vendor_status, "
    "amount = excluded.amount, updated_at = excluded.updated_at, seq = excluded.seq "
    "where (excluded.updated_at, excluded.seq) > (orders.updated_at, orders.seq)"
)
PG_ROW = "(%s, %s, %s, %s, %s, %s)"
MYSQL_NEWER = "(new.updated_at, new.seq) > (orders.updated_at, orders.seq)"
MYSQL_SET = "as new on duplicate key update " + ", ".join(
    f"{column} = if({MYSQL_NEWER}, new.{column}, orders.{column})"
    for column in ("status", "vendor_status", "amount", "seq", "updated_at")
)
MYSQL_STAGE_SET = "on duplicate key update " + ", ".join(
    f"{column} = if((s.updated_at, s.seq) > (orders.updated_at, orders.seq), s.{column}, orders.{column})"
    for column in ("status", "vendor_status", "amount", "seq", "updated_at")
)
START = datetime(2026, 11, 2, tzinfo=UTC)
BATCH = 1000


def source_rows(count: int) -> list[tuple[object, ...]]:
    rows = []
    for n in range(count):
        key = f"{n % (count - count // 100):08d}"
        rows.append((key, "paid", "paid", Decimal(n * 7919 % 10_000_000) / 100, START + timedelta(seconds=n), n % 5))
    return rows


def older_half(rows: list[tuple[object, ...]]) -> list[tuple[object, ...]]:
    keys = dict.fromkeys(row[0] for row in rows[::2])
    return [(key, "placed", "placed", Decimal("1.00"), START - timedelta(days=1), 0) for key in keys]


def newest_per_key(rows: list[tuple[object, ...]]) -> list[tuple[object, ...]]:
    newest: dict[object, tuple[object, ...]] = {}
    for row in rows:
        held = newest.get(row[0])
        if held is None or (row[4], row[5]) > (held[4], held[5]):
            newest[row[0]] = row
    return list(newest.values())


def batches(rows: list[tuple[object, ...]]) -> list[list[tuple[object, ...]]]:
    return [rows[i : i + BATCH] for i in range(0, len(rows), BATCH)]


def flat(rows: list[tuple[object, ...]]) -> list[object]:
    return [value for row in rows for value in row]


def pg_paths(cur: object) -> dict[str, object]:
    upsert = f"insert into orders ({COLUMNS}) values {PG_ROW} {PG_SET}"

    def executemany(rows: list[tuple[object, ...]]) -> None:
        cur.executemany(upsert, rows)

    def multi_row_values(rows: list[tuple[object, ...]]) -> None:
        for batch in batches(newest_per_key(rows)):
            cur.execute(f"insert into orders ({COLUMNS}) values {', '.join([PG_ROW] * len(batch))} {PG_SET}", flat(batch))

    def copy_then_merge(rows: list[tuple[object, ...]]) -> None:
        cur.execute("create temp table stage (like orders including defaults) on commit drop")
        with cur.copy(f"copy stage ({COLUMNS}) from stdin") as copy:
            for row in rows:
                copy.write_row(row)
        cur.execute(
            f"insert into orders ({COLUMNS}) select distinct on (order_id) {COLUMNS} from stage "
            f"order by order_id, updated_at desc, seq desc {PG_SET}"
        )

    return {"executemany": executemany, "multi_row_values": multi_row_values, "copy_then_merge": copy_then_merge}


def mysql_paths(cur: object) -> dict[str, object]:
    upsert = f"insert into orders ({COLUMNS}) values {PG_ROW} {MYSQL_SET}"

    def executemany(rows: list[tuple[object, ...]]) -> None:
        cur.executemany(upsert, rows)

    def multi_row_values(rows: list[tuple[object, ...]]) -> None:
        for batch in batches(newest_per_key(rows)):
            cur.execute(f"insert into orders ({COLUMNS}) values {', '.join([PG_ROW] * len(batch))} {MYSQL_SET}",
                        flat(batch))

    def staging_then_merge(rows: list[tuple[object, ...]]) -> None:
        cur.execute("drop temporary table if exists stage")
        cur.execute(MYSQL_STAGE_DDL)
        cur.executemany(f"insert into stage ({COLUMNS}) values {PG_ROW}", rows)
        cur.execute(
            f"insert into orders ({COLUMNS}) select {COLUMNS} from (select {COLUMNS}, row_number() over "
            "(partition by order_id order by updated_at desc, seq desc) as rn from stage) s where s.rn = 1 "
            f"{MYSQL_STAGE_SET}"
        )

    return {"executemany": executemany, "multi_row_values": multi_row_values, "staging_then_merge": staging_then_merge}


def fingerprint(cur: object) -> str:
    cur.execute("select count(*), sum(amount), sum(seq), min(order_id), max(order_id) from orders")
    count, amount, seq, low, high = cur.fetchone()
    return json.dumps([int(count), str(amount), int(seq), low, high])


def mysql_rows(rows: list[tuple[object, ...]]) -> list[tuple[object, ...]]:
    return [(*row[:4], row[4].astimezone(UTC).replace(tzinfo=None), row[5]) for row in rows]


def measure(engine: str, conn: object, paths: dict[str, object], rows: list[tuple[object, ...]], runs: int) -> None:
    cur = conn.cursor()
    prepare = mysql_rows if engine == "mysql" else list
    loaded, seed = prepare(rows), prepare(older_half(rows))
    insert_seed = f"insert into orders ({COLUMNS}) values {PG_ROW}"
    for name, path in paths.items():
        seconds = []
        for attempt in range(runs + 1):
            cur.execute("delete from orders")
            cur.executemany(insert_seed, seed)
            conn.commit()
            began = time.perf_counter()
            path(loaded)
            conn.commit()
            if attempt:
                seconds.append(time.perf_counter() - began)
        median = statistics.median(seconds)
        print(json.dumps({
            "engine": engine, "path": name, "rows": len(rows), "runs": [round(s, 3) for s in seconds],
            "median_s": round(median, 3), "rows_per_s": round(len(rows) / median), "fingerprint": fingerprint(cur),
        }), flush=True)


def postgres(database: str) -> object:
    import psycopg

    server = os.environ["DE_PG_DSN"]
    with psycopg.connect(server, autocommit=True) as admin:
        if not admin.execute("select 1 from pg_database where datname = %s", (database,)).fetchone():
            admin.execute(psycopg.sql.SQL("create database {}").format(psycopg.sql.Identifier(database)))
    conn = psycopg.connect(server.rsplit("/", 1)[0] + "/" + database)
    conn.execute("drop table if exists orders")
    conn.execute(PG_DDL)
    conn.commit()
    return conn


def mysql(database: str) -> object:
    import pymysql

    url = urlparse(os.environ["DE_MYSQL_DSN"])
    conn = pymysql.connect(host=url.hostname, port=url.port, user=url.username, password=url.password)
    cur = conn.cursor()
    cur.execute(f"create database if not exists `{database}`")
    cur.execute(f"use `{database}`")
    cur.execute("set session time_zone = '+00:00'")
    cur.execute("drop table if exists orders")
    cur.execute(MYSQL_DDL)
    conn.commit()
    return conn


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Time three bulk upsert paths on Postgres and MySQL.")
    parser.add_argument("--rows", type=int, default=20_000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--database", required=True)
    args = parser.parse_args(argv)
    rows = source_rows(args.rows)
    for engine, opener, paths in (("postgres", postgres, pg_paths), ("mysql", mysql, mysql_paths)):
        conn = opener(args.database)
        measure(engine, conn, paths(conn.cursor()), rows, args.runs)
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
