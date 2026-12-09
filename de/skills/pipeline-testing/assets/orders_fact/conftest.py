import os
import sqlite3
from collections import Counter
from urllib.parse import urlparse

import pytest

DATABASE = os.environ.get("ORDERS_FACT_DB", "a6")
TABLES_PER_TEST = os.environ.get("ORDERS_FACT_TABLES") == "per_test"
TABLES = ["fct_orders", "stg_order_events", "customer_segments", "accounts"]
FACT_COLUMNS = "order_date, order_id, tenant_id, account_id, segment, amount_cents"
MYSQL_SQL_MODE = (
    "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,"
    "NO_ENGINE_SUBSTITUTION"
)
PRODUCTION = {
    "postgres": {"show timezone": "UTC", "show transaction_isolation": "read committed"},
    "mysql": {
        "select @@session.time_zone": "+00:00",
        "select @@session.sql_mode": MYSQL_SQL_MODE,
        "select @@session.transaction_isolation": "REPEATABLE-READ",
    },
}
SESSION = {
    "postgres": ["set timezone to 'UTC'", "set transaction_isolation to 'read committed'"],
    "mysql": [
        "set session time_zone = '+00:00'",
        f"set session sql_mode = '{MYSQL_SQL_MODE}'",
        "set session transaction_isolation = 'REPEATABLE-READ'",
    ],
}
TYPES = {
    "sqlite": {"key": "text", "ts": "timestamp", "stamp": "text default current_timestamp"},
    "postgres": {"key": "text", "ts": "timestamp(6)", "stamp": "timestamptz default now()"},
    "mysql": {"key": "varchar(16)", "ts": "datetime(6)", "stamp": "timestamp(6) default current_timestamp(6)"},
}
DDL = [
    "create table accounts (tenant_id {key} not null, account_id {key} not null, primary key (tenant_id, account_id))",
    "create table customer_segments (tenant_id {key} not null, account_id {key} not null, segment {key} not null, "
    "valid_from {ts} not null, valid_to {ts} not null)",
    "create table stg_order_events (order_id {key} not null, tenant_id {key} not null, account_id {key} not null, "
    "amount_cents bigint not null, event_ts {ts} not null, updated_at {ts} not null, ingest_seq bigint not null, "
    "op char(1) not null)",
    "create table fct_orders (order_date date not null, order_id {key} not null, tenant_id {key} not null, "
    "account_id {key} not null, segment {key} not null, amount_cents bigint not null, loaded_at {stamp}, "
    "primary key (order_date, order_id))",
]
LOCK_WAITS = {
    "postgres": "select count(*) from pg_stat_activity where datname = current_database() and wait_event_type = 'Lock'",
    "mysql": "select count(*) from information_schema.innodb_trx where trx_state = 'LOCK WAIT'",
}


def dsn(variable):
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f"not run: {variable} is unset")
    return value


def run(conn, *statements):
    cursor = conn.cursor()
    for sql in statements:
        cursor.execute(sql)
    cursor.close()
    conn.commit()


def postgres_connect(*, admin=False):
    psycopg = pytest.importorskip("psycopg")
    server = dsn("DE_PG_DSN")
    if admin:
        return psycopg.connect(server, autocommit=True)
    conn = psycopg.connect(server.rsplit("/", 1)[0] + "/" + DATABASE)
    run(conn, *SESSION["postgres"])
    return conn


def mysql_connect(*, admin=False):
    pymysql = pytest.importorskip("pymysql")
    url = urlparse(dsn("DE_MYSQL_DSN"))
    login = {"host": url.hostname, "port": url.port, "user": url.username, "password": url.password}
    if admin:
        return pymysql.connect(**login, autocommit=True)
    conn = pymysql.connect(**login, database=DATABASE, autocommit=False)
    run(conn, *SESSION["mysql"])
    return conn


class Engine:
    def __init__(self, name, connect, paramstyle, mark):
        self.name = name
        self.paramstyle = paramstyle
        self.mark = mark
        self._connect = connect
        self.conn = connect()
        self.opened = [self.conn]

    def connect(self, **options):
        conn = self._connect(**options)
        self.opened.append(conn)
        return conn

    def rows(self, sql, conn=None):
        cursor = (conn or self.conn).cursor()
        cursor.execute(sql)
        found = [tuple(row) for row in cursor.fetchall()]
        cursor.close()
        (conn or self.conn).commit()
        return found

    def insert(self, table, rows):
        if not rows:
            return
        cursor = self.conn.cursor()
        marks = ", ".join([self.mark] * len(rows[0]))
        cursor.executemany(f"insert into {table} values ({marks})", rows)
        cursor.close()
        self.conn.commit()

    def lock_waits(self, watcher):
        return self.rows(LOCK_WAITS[self.name], watcher)[0][0]

    def close(self):
        for conn in self.opened:
            conn.close()


def created(name):
    if name == "postgres":
        admin = postgres_connect(admin=True)
        if not admin.execute("select 1 from pg_database where datname = %s", (DATABASE,)).fetchone():
            admin.execute(f'create database "{DATABASE}"')
        admin.close()
        engine = Engine("postgres", postgres_connect, "pyformat", "%s")
    else:
        admin = mysql_connect(admin=True)
        run(admin, f"create database if not exists `{DATABASE}`")
        admin.close()
        engine = Engine("mysql", mysql_connect, "pyformat", "%s")
    run(engine.conn, *(f"drop table if exists {table}" for table in TABLES))
    run(engine.conn, *(sql.format(**TYPES[name]) for sql in DDL))
    return engine


@pytest.fixture(scope="session")
def servers():
    opened = {}
    yield opened
    for engine in opened.values():
        engine.close()


@pytest.fixture(params=["sqlite", "postgres", "mysql"])
def db(request, servers, tmp_path):
    name = request.param
    if name == "sqlite":
        path = tmp_path / "orders.db"

        def connect(timeout=5.0):
            return sqlite3.connect(path, timeout=timeout, detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False)

        engine = Engine("sqlite", connect, "named", "?")
        run(engine.conn, *(sql.format(**TYPES["sqlite"]) for sql in DDL))
        yield engine
        engine.close()
        return
    if TABLES_PER_TEST and name in servers:
        servers.pop(name).close()
    if name not in servers:
        servers[name] = created(name)
    engine = servers[name]
    run(engine.conn, *(f"delete from {table}" for table in TABLES))
    yield engine
    for conn in engine.opened[1:]:
        conn.close()
    del engine.opened[1:]


def fact(db, day=None):
    where = "" if day is None else f" where order_date = '{day.isoformat()}'"
    return Counter(db.rows(f"select {FACT_COLUMNS} from fct_orders{where}"))
