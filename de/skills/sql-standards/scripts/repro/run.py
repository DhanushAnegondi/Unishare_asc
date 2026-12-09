import argparse
import json
import os
import sys
from types import SimpleNamespace
from urllib.parse import unquote, urlparse

from cases import CASES, DIALECT, dialect


def database(dsn):
    url = urlparse(dsn)
    if url.scheme.startswith("mysql"):
        import pymysql

        def connect(**options):
            return pymysql.connect(host=url.hostname, port=url.port or 3306, user=unquote(url.username or ""),
                                   password=unquote(url.password or ""), database=url.path.lstrip("/") or None,
                                   autocommit=True, **options)

        return SimpleNamespace(name="mysql", connect=connect, error=pymysql.MySQLError)
    try:
        import psycopg

        return SimpleNamespace(name="postgres", connect=lambda **options: psycopg.connect(dsn, autocommit=True),
                               error=psycopg.Error)
    except ImportError:
        import psycopg2

        def connect(**options):
            conn = psycopg2.connect(dsn)
            conn.autocommit = True
            return conn

        return SimpleNamespace(name="postgres", connect=connect, error=psycopg2.Error)


def main():
    parser = argparse.ArgumentParser(description="Run the sql-standards dialect probes and failure cases on one engine.")
    parser.add_argument("--dsn-env", required=True, help="environment variable holding a postgresql:// or mysql:// DSN")
    parser.add_argument("--case", action="append", help="run only this case or dialect:<topic>; repeatable")
    args = parser.parse_args()
    unknown = set(args.case or []) - set(CASES) - {f"dialect:{topic}" for topic in DIALECT}
    if unknown:
        print(f"unknown case: {', '.join(sorted(unknown))}", file=sys.stderr)
        sys.exit(2)
    dsn = os.environ.get(args.dsn_env)
    if not dsn:
        print(f"not run: {args.dsn_env} is unset", file=sys.stderr)
        sys.exit(2)
    db = database(dsn)
    wanted = set(args.case or [])
    conn = db.connect()
    for topic in DIALECT:
        if wanted and f"dialect:{topic}" not in wanted:
            continue
        value, applies = dialect(db, conn, topic)
        if applies:
            print(json.dumps({"case": f"dialect:{topic}", "engine": db.name, "value": value}))
    for name, (case, engines) in CASES.items():
        if db.name in engines and (not wanted or name in wanted):
            print(json.dumps({"case": name, "engine": db.name, **case(db)}), flush=True)


if __name__ == "__main__":
    main()
