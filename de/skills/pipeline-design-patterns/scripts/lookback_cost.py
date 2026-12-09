import argparse
import sys

import duckdb

START = "2026-11-01 00:00:00"


def seed(con, changes, hours, longest_gap_s):
    con.execute(f"""
        CREATE TABLE changes AS
        SELECT i AS id, stamped_at,
               stamped_at + to_milliseconds(CASE
                   WHEN hash(i, 'kind') % 1000 < 980 THEN hash(i, 'gap') % 2000
                   WHEN hash(i, 'kind') % 1000 < 999 THEN 2000 + hash(i, 'gap') % 58000
                   ELSE 60000 + hash(i, 'gap') % ({longest_gap_s * 1000} - 60000) END::BIGINT) AS committed_at
        FROM (SELECT i, TIMESTAMP '{START}' + to_milliseconds((hash(i, 'stamp') % ({hours} * 3600000))::BIGINT) AS stamped_at
              FROM range({changes}) AS t(i))
    """)


def measure(con, hours, cadence, lookback):
    return con.execute(f"""
        WITH runs AS (
            SELECT TIMESTAMP '{START}' + INTERVAL {cadence} MINUTE * k AS t
            FROM range(1, {hours * 60 // cadence} + 1) AS r(k)
        ),
        reads AS (
            SELECT r.t, c.id FROM runs r JOIN changes c
              ON c.committed_at <= r.t AND c.stamped_at < r.t
             AND c.stamped_at >= r.t - INTERVAL {cadence + lookback} MINUTE
        ),
        steady AS (
            SELECT count(*) AS rows_read FROM reads
            WHERE t >= TIMESTAMP '{START}' + INTERVAL {cadence + lookback} MINUTE GROUP BY t
        )
        SELECT (SELECT count(*) FROM changes WHERE committed_at <= (SELECT max(t) FROM runs))
                   - (SELECT count(DISTINCT id) FROM reads),
               (SELECT avg(rows_read) FROM steady),
               (SELECT count(*) FROM changes) * {cadence} / ({hours} * 60.0),
               (SELECT count(*) FROM changes WHERE committed_at <= (SELECT max(t) FROM runs)
                   AND stamped_at < TIMESTAMP '{START}'
                       + INTERVAL {cadence} MINUTE * ceil(epoch_ms(committed_at - TIMESTAMP '{START}') / {cadence * 60000.0})::BIGINT
                       - INTERVAL {cadence + lookback} MINUTE)
    """).fetchone()


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--changes", type=int, default=200_000)
    parser.add_argument("--hours", type=int, default=168)
    parser.add_argument("--longest-gap-s", type=int, default=1200)
    parser.add_argument("--arms", default="60:0,60:5,60:30,60:4320,10:30")
    args = parser.parse_args(argv)
    con = duckdb.connect()
    con.execute("SET threads = 2")
    seed(con, args.changes, args.hours, args.longest_gap_s)
    print(f"changes {args.changes} over {args.hours} h, longest stamp-to-commit gap {args.longest_gap_s} s")
    print("| cadence min | lookback min | rows missed | rows read per run | changed per run | re-read factor | (cadence + lookback) / cadence |")
    print("|---|---|---|---|---|---|---|")
    wrong = []
    for arm in args.arms.split(","):
        cadence, lookback = map(int, arm.split(":"))
        missed, read_per_run, changed_per_run, modelled_missed = measure(con, args.hours, cadence, lookback)
        factor, predicted = read_per_run / changed_per_run, (cadence + lookback) / cadence
        print(f"| {cadence} | {lookback} | {missed} | {read_per_run:.0f} | {changed_per_run:.0f} | {factor:.2f} | {predicted:.2f} |")
        if missed != modelled_missed or abs(factor - predicted) > 0.05 * predicted:
            wrong.append(arm)
    if wrong:
        print(f"arms off the model: {wrong}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
