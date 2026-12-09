import argparse
import json
import sys
import time

from connect import from_env, one, rows

STATS = "select n_tup_upd, n_tup_hot_upd from pg_stat_user_tables where relid = %s::regclass"


def main():
    parser = argparse.ArgumentParser(description="Run one update per id and report the heap-only share and WAL bytes per 10k updates.")
    parser.add_argument("--dsn-env", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--update", required=True, help="update statement with one %%s for the id")
    parser.add_argument("--ids", required=True, help="query returning the ids to update")
    args = parser.parse_args()
    db = from_env(args.dsn_env)
    if db.name != "postgres":
        print("not run: heap-only updates and WAL bytes are Postgres counters", file=sys.stderr)
        sys.exit(2)
    reader = db.connect()
    ids = [int(r[0]) for r in rows(reader, args.ids)]
    before = rows(reader, STATS, (args.table,))[0]
    writer = db.connect()
    rows(writer, "begin")
    wal = 0
    for id_ in ids:
        plan = one(writer, "explain (analyze, wal, timing off, format json) " + args.update.replace("%s", str(id_)))
        wal += (json.loads(plan) if isinstance(plan, str) else plan)[0]["Plan"]["WAL Bytes"]
    rows(writer, "commit")
    writer.close()
    for _ in range(100):
        rows(reader, "select pg_stat_clear_snapshot()")
        after = rows(reader, STATS, (args.table,))[0]
        if after[0] - before[0] >= len(ids):
            break
        time.sleep(0.1)
    updated, hot = after[0] - before[0], after[1] - before[1]
    print(json.dumps({"updates": updated, "hot_ratio": round(hot / updated, 3) if updated else None,
                      "wal_bytes_per_10k": round(wal * 10000 / len(ids)) if ids else None}))
    if updated < len(ids):
        sys.exit(f"statistics counted {updated} of {len(ids)} updates")


if __name__ == "__main__":
    main()
