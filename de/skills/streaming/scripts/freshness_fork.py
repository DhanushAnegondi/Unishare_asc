import argparse
import json
import math
import random
import sys
import time

import duckdb
import pandas as pd


def landed_events(n, day_s, seed):
    rng = random.Random(seed)
    ingest = sorted(rng.uniform(0, day_s) for _ in range(n))
    return [(i, t, t - rng.lognormvariate(1.0, 1.2)) for i, t in enumerate(ingest)]


def read_landed(path):
    db = duckdb.connect()
    rows = db.execute("select event_id, ingest_time, event_time from read_csv(?, header = true, "
                      "columns = {'event_id': 'VARCHAR', 'ingest_time': 'DOUBLE', 'event_time': 'DOUBLE'}) "
                      "order by ingest_time", [str(path)]).fetchall()
    db.close()
    return rows


def percentile(values, share):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(share * len(ordered)) - 1)]


def landing_db(events):
    db = duckdb.connect()
    db.execute("set threads = 1")
    db.register("landed", pd.DataFrame(events, columns=["event_id", "ingest_time", "event_time"]))
    db.execute("create table landing as select * from landed")
    return db


def run_arm(events, interval_s, day_s):
    db = landing_db(events)
    db.execute("create table target as select * from landing limit 0")
    done_at, busy = {}, 0.0
    for run in range(1, math.ceil(day_s / interval_s) + 1):
        started = time.perf_counter()
        db.execute("insert into target select * from landing where ingest_time > ? and ingest_time <= ?",
                   [(run - 1) * interval_s, run * interval_s])
        elapsed = time.perf_counter() - started
        busy += elapsed
        done_at[run] = run * interval_s + elapsed
    loaded = db.execute("select count(*) from target").fetchone()[0]
    db.close()
    freshness = [done_at[max(1, math.ceil(t / interval_s))] - t for _, t, _ in events]
    return {"interval_s": interval_s, "runs": len(done_at), "loaded": loaded,
            "p95_freshness_s": round(percentile(freshness, 0.95), 1), "engine_s": round(busy, 3)}


def lateness(events):
    db = landing_db(events)
    p99, p999 = db.execute("select quantile_cont(ingest_time - event_time, [0.99, 0.999]) from landing").fetchone()[0]
    db.close()
    return {"p99_s": round(p99, 1), "p999_s": round(p999, 1)}


def decide(arms, need_s):
    meeting = [a for a in arms if a["p95_freshness_s"] <= need_s]
    if not meeting:
        return None
    return min(meeting, key=lambda a: (a["engine_s"], -a["interval_s"]))["interval_s"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Scheduled runs at each interval on one day; --landed PATH replays "
                                                 "a CSV of event_id, ingest_time, event_time in seconds from midnight.")
    parser.add_argument("--events", type=int, default=86_400)
    parser.add_argument("--day-s", type=int, default=86_400)
    parser.add_argument("--interval", type=int, action="append", required=True)
    parser.add_argument("--need-s", type=float, required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--landed")
    args = parser.parse_args(argv)
    events = read_landed(args.landed) if args.landed else landed_events(args.events, args.day_s, args.seed)
    arms = [run_arm(events, interval, args.day_s) for interval in args.interval]
    winner = decide(arms, args.need_s)
    print(json.dumps({"lateness": lateness(events), "arms": arms, "need_s": args.need_s, "winner_interval_s": winner}))
    return 0 if winner is not None else 1


if __name__ == "__main__":
    sys.exit(main())
