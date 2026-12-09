import argparse
import json
import time

from connect import from_env, one, rows

HELD = "select distinct mode from pg_locks where relation = %s::regclass and pid = pg_backend_pid() and granted order by mode"


def storage_identity(db, conn, table):
    if db.name == "postgres":
        return one(conn, "select pg_relation_filenode(%s::regclass)", (table,))
    return one(conn, "select table_id from information_schema.innodb_tables where name = concat(database(), '/', %s)", (table,))


def main():
    parser = argparse.ArgumentParser(description="Run one DDL statement on a rehearsal copy and report whether it rewrote the table, the seconds and, on Postgres, the lock modes it held.")
    parser.add_argument("--dsn-env", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--ddl", required=True)
    parser.add_argument("--session", action="append", default=[], help="statement run first on the same connection; repeatable")
    args = parser.parse_args()
    db = from_env(args.dsn_env)
    conn = db.connect()
    for statement in args.session:
        rows(conn, statement)
    before = storage_identity(db, conn, args.table)
    explicit = db.name == "postgres" and "concurrently" not in args.ddl.lower()
    if explicit:
        rows(conn, "begin")
    start = time.perf_counter()
    try:
        rows(conn, args.ddl)
    except db.error as exc:
        print(json.dumps({"error": db.code(exc), "seconds": round(time.perf_counter() - start, 3)}))
        if explicit:
            rows(conn, "rollback")
        return
    seconds = round(time.perf_counter() - start, 3)
    result = {"rewrote": None, "seconds": seconds}
    if explicit:
        result["locks"] = [row[0] for row in rows(conn, HELD, (args.table,))]
        rows(conn, "commit")
    result["rewrote"] = storage_identity(db, conn, args.table) != before
    print(json.dumps(result))


if __name__ == "__main__":
    main()
