import os
import sys
from types import SimpleNamespace
from urllib.parse import unquote, urlparse


def code(exc):
    if exc.args and isinstance(exc.args[0], int):
        return exc.args[0]
    return getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)


def database(dsn):
    url = urlparse(dsn)
    if url.scheme.startswith("mysql"):
        import pymysql
        from pymysql.constants import CLIENT

        def connect():
            return pymysql.connect(host=url.hostname, port=url.port or 3306, user=unquote(url.username or ""),
                                   password=unquote(url.password or ""), database=url.path.lstrip("/") or None, autocommit=True,
                                   client_flag=CLIENT.FOUND_ROWS)

        return SimpleNamespace(name="mysql", connect=connect, error=pymysql.MySQLError, code=code)
    try:
        import psycopg

        return SimpleNamespace(name="postgres", connect=lambda: psycopg.connect(dsn, autocommit=True), error=psycopg.Error, code=code)
    except ImportError:
        import psycopg2

        def connect():
            conn = psycopg2.connect(dsn)
            conn.autocommit = True
            return conn

        return SimpleNamespace(name="postgres", connect=connect, error=psycopg2.Error, code=code)


def from_env(variable):
    dsn = os.environ.get(variable)
    if not dsn:
        print(f"not run: {variable} is unset", file=sys.stderr)
        sys.exit(2)
    return database(dsn)


def rows(conn, statement, params=None):
    cur = conn.cursor()
    cur.execute(statement, params)
    return cur.fetchall() if cur.description else cur.rowcount


def one(conn, statement, params=None):
    return rows(conn, statement, params)[0][0]
