from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

from orders_loader.sinks import MYSQL, POSTGRES, SQLITE, InMemoryOrderSink, OrderSink, SqlOrderSink

DATABASE = os.environ.get("ORDERS_LOADER_DB", "a6")

DDL = {
    "sqlite": "create table orders (order_id text primary key, status text not null, "
    "vendor_status text not null, amount text not null, updated_at text not null, seq integer not null)",
    "postgres": "create table orders (order_id text primary key, status text not null, "
    "vendor_status text not null, amount numeric(18,2) not null, updated_at timestamptz not null, "
    "seq bigint not null)",
    "mysql": "create table orders (order_id varchar(64) primary key, status varchar(32) not null, "
    "vendor_status varchar(64) not null, amount decimal(18,2) not null, updated_at datetime(6) not null, "
    "seq bigint not null)",
}


def dsn(variable: str) -> str:
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"not run: {variable} is unset")
    return value


def postgres_conn(*, reader: bool = False) -> Any:
    psycopg = pytest.importorskip("psycopg")
    server = dsn("DE_PG_DSN")
    if reader:
        return psycopg.connect(server.rsplit("/", 1)[0] + "/" + DATABASE, autocommit=True)
    admin = psycopg.connect(server, autocommit=True)
    if not admin.execute("select 1 from pg_database where datname = %s", (DATABASE,)).fetchone():
        admin.execute(f'create database "{DATABASE}"')
    admin.close()
    conn = psycopg.connect(server.rsplit("/", 1)[0] + "/" + DATABASE)
    conn.execute("drop table if exists orders")
    conn.execute(DDL["postgres"])
    conn.commit()
    return conn


def mysql_conn(*, reader: bool = False) -> Any:
    pymysql = pytest.importorskip("pymysql")
    url = urlparse(dsn("DE_MYSQL_DSN"))
    login = {"host": url.hostname, "port": url.port, "user": url.username, "password": url.password}
    if reader:
        return pymysql.connect(**login, database=DATABASE, autocommit=True)
    conn = pymysql.connect(**login, autocommit=False)
    with conn.cursor() as cur:
        cur.execute(f"create database if not exists `{DATABASE}`")
        cur.execute(f"use `{DATABASE}`")
        cur.execute("set session time_zone = '+00:00'")
        cur.execute("drop table if exists orders")
        cur.execute(DDL["mysql"])
    conn.commit()
    return conn


def sqlite_conn(path: str = ":memory:", *, reader: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    if not reader:
        conn.execute(DDL["sqlite"])
        conn.commit()
    return conn


OPENERS: dict[str, Callable[..., Any]] = {
    "sqlite": sqlite_conn,
    "postgres": postgres_conn,
    "mysql": mysql_conn,
}


@pytest.fixture(scope="session")
def connections() -> Iterator[dict[str, Any]]:
    opened: dict[str, Any] = {}
    yield opened
    for conn in opened.values():
        conn.close()


DIALECTS = {"sqlite": SQLITE, "postgres": POSTGRES, "mysql": MYSQL}


def emptied_sink(engine: str, connections: dict[str, Any]) -> SqlOrderSink:
    if engine not in connections:
        connections[engine] = OPENERS[engine]()
    conn = connections[engine]
    cursor = conn.cursor()
    cursor.execute("delete from orders")
    cursor.close()
    conn.commit()
    return SqlOrderSink(conn, DIALECTS[engine])


@pytest.fixture(params=["fake", "sqlite", "postgres", "mysql"])
def sink(request: pytest.FixtureRequest, connections: dict[str, Any]) -> OrderSink:
    if request.param == "fake":
        return InMemoryOrderSink()
    return emptied_sink(request.param, connections)


@pytest.fixture(params=["sqlite", "postgres", "mysql"])
def writer_and_reader(
    request: pytest.FixtureRequest, tmp_path: Path, connections: dict[str, Any]
) -> Iterator[tuple[OrderSink, Callable[[], int]]]:
    engine = request.param
    if engine == "sqlite":
        path = str(tmp_path / "orders.db")
        writer = sqlite_conn(path)
        sink: OrderSink = SqlOrderSink(writer, SQLITE)
        reader = sqlite_conn(path, reader=True)
    else:
        sink = emptied_sink(engine, connections)
        reader = OPENERS[engine](reader=True)

    def committed_rows() -> int:
        cursor = reader.cursor()
        cursor.execute("select count(*) from orders")
        count = int(cursor.fetchone()[0])
        cursor.close()
        return count

    yield sink, committed_rows
    reader.close()
    if engine == "sqlite":
        writer.close()
