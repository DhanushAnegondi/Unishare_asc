import argparse
import json
import math
import threading
import time

from connect import from_env, rows

WAITING = {
    "postgres": "select 1 from pg_locks where relation = %s::regclass and not granted",
    "mysql": "select 1 from performance_schema.metadata_locks where object_schema = database() and object_name = %s and lock_status = 'PENDING'",
}


def wait_until_queued(db, table, ddl):
    monitor = db.connect()
    while ddl.is_alive() and not rows(monitor, WAITING[db.name], (table,)):
        time.sleep(0.005)
    monitor.close()


def main():
    parser = argparse.ArgumentParser(description="Hold a read lock, queue a DDL behind it and time a reader that arrives while the DDL waits.")
    parser.add_argument("--dsn-env", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--ddl", required=True)
    parser.add_argument("--reader", required=True)
    parser.add_argument("--hold", type=float, default=3.0, help="seconds the open transaction keeps its lock")
    parser.add_argument("--lock-timeout-ms", type=int)
    args = parser.parse_args()
    db = from_env(args.dsn_env)
    postgres = db.name == "postgres"
    effective_ms = args.lock_timeout_ms if postgres or args.lock_timeout_ms is None else max(1, math.ceil(args.lock_timeout_ms / 1000)) * 1000
    holder = db.connect()
    rows(holder, "begin" if postgres else "start transaction")
    rows(holder, f"select 1 from {args.table} limit 1")
    result = {"effective_timeout_ms": effective_ms}

    def run_ddl():
        conn = db.connect()
        if args.lock_timeout_ms is not None:
            rows(conn, f"set lock_timeout = '{effective_ms}ms'" if postgres else f"set session lock_wait_timeout = {effective_ms // 1000}")
        start = time.perf_counter()
        try:
            rows(conn, args.ddl)
            result["ddl"] = "ok"
        except db.error as exc:
            result["ddl"] = {"error": db.code(exc)}
        result["ddl_seconds"] = round(time.perf_counter() - start, 3)

    def run_reader():
        conn = db.connect()
        start = time.perf_counter()
        rows(conn, args.reader)
        result["reader_seconds"] = round(time.perf_counter() - start, 3)

    started = time.perf_counter()
    ddl = threading.Thread(target=run_ddl)
    ddl.start()
    wait_until_queued(db, args.table, ddl)
    reader = threading.Thread(target=run_reader)
    reader.start()
    time.sleep(max(0.0, args.hold - (time.perf_counter() - started)))
    rows(holder, "commit")
    ddl.join()
    reader.join()
    print(json.dumps(result))


if __name__ == "__main__":
    main()
