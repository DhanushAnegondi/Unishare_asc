import argparse
import json
import statistics
import time

from connect import from_env, one, rows


def plan_of(conn, statement):
    plan = one(conn, f"explain (analyze, wal, timing off, format json) {statement}")
    return (json.loads(plan) if isinstance(plan, str) else plan)[0]["Plan"]


def binlog_bytes(conn):
    return sum(int(row[1]) for row in rows(conn, "show binary logs"))


def run_batch(db, conn, statement):
    if db.name == "postgres":
        plan = plan_of(conn, statement)
        scan = plan["Plans"][0]
        return int(scan["Actual Rows"] * scan["Actual Loops"]), plan["WAL Bytes"]
    before = binlog_bytes(conn)
    matched = rows(conn, statement)
    return matched, binlog_bytes(conn) - before


def pick(trials, budget_ms):
    return max((t["size"] for t in trials if t["max_ms"] <= budget_ms), default=None)


def main():
    parser = argparse.ArgumentParser(description="Time keyset backfill batches at several sizes. On the target the batches are the first batches of the real backfill.")
    parser.add_argument("--dsn-env", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--key", required=True, help="integer key the batches walk in ranges")
    parser.add_argument("--set", required=True, help="assignment list of the update")
    parser.add_argument("--where", help="extra predicate; the walk starts at the lowest key that matches it")
    parser.add_argument("--sizes", default="1000,5000,20000")
    parser.add_argument("--batches", type=int, default=3)
    parser.add_argument("--budget-ms", type=float, required=True, help="longest a batch may hold its row locks")
    args = parser.parse_args()
    db = from_env(args.dsn_env)
    conn = db.connect()
    extra = f" and ({args.where})" if args.where else ""
    cursor = int(one(conn, f"select min({args.key}) from {args.table} where 1 = 1{extra}"))
    trials = []
    for size in (int(s) for s in args.sizes.split(",")):
        elapsed, changed, log_bytes = [], 0, 0
        for _ in range(args.batches):
            statement = f"update {args.table} set {args.set} where {args.key} >= {cursor} and {args.key} < {cursor + size}{extra}"
            start = time.perf_counter()
            batch_rows, batch_bytes = run_batch(db, conn, statement)
            elapsed.append(round((time.perf_counter() - start) * 1000, 1))
            changed, log_bytes, cursor = changed + batch_rows, log_bytes + batch_bytes, cursor + size
        trial = {"size": size, "rows": changed, "median_ms": statistics.median(elapsed), "max_ms": max(elapsed),
                 "log_bytes_per_10k": round(log_bytes * 10000 / changed) if changed else None, "next_key": cursor}
        trials.append(trial)
        print(json.dumps(trial), flush=True)
    print(json.dumps({"pick": pick(trials, args.budget_ms), "budget_ms": args.budget_ms}))


if __name__ == "__main__":
    main()
