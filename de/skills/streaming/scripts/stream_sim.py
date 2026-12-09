from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import zlib
from collections import Counter, deque
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Message:
    topic: str
    partition: int
    offset: int
    event_id: str
    key: str
    version: int
    amount: int
    poison: bool = False


def orders_log(n=12, keys=4, poison=(7,), partitions=3, topic="orders"):
    log = [[] for _ in range(partitions)]
    for i in range(n):
        key = f"o-{i % keys}"
        partition = zlib.crc32(key.encode()) % partitions
        log[partition].append(Message(topic, partition, len(log[partition]), f"e-{i:02d}", key, i // keys + 1,
                                      100 * (i + 1), i in poison))
    return log


SINK_DDL = """
create table state(key text primary key, version integer not null, amount integer not null);
create table totals(key text primary key, amount integer not null);
create table facts(event_id text, topic text, partition integer, source_offset integer, amount integer,
                   unique({dedup}));
create table offsets(partition integer primary key, next integer not null);
create table writers(writer_id text primary key, last_batch integer not null);
"""
GUARDED_UPSERT = ("insert into state values (?, ?, ?) on conflict(key) do update "
                  "set version = excluded.version, amount = excluded.amount where excluded.version > state.version")
BLIND_UPSERT = ("insert into state values (?, ?, ?) on conflict(key) do update "
                "set version = excluded.version, amount = excluded.amount")
INCREMENT = "insert into totals values (?, ?) on conflict(key) do update set amount = totals.amount + excluded.amount"
FACT = "insert or ignore into facts values (?, ?, ?, ?, ?)"
FENCE = "update offsets set next = ? where partition = ? and next = ?"


class Crash(Exception):
    pass


class Fenced(Exception):
    pass


class BreakerOpen(Exception):
    pass


class Transient(Crash):
    pass


def fail_once(event_id):
    armed = [True]

    def enrich(m):
        if m.event_id == event_id and armed[0]:
            armed[0] = False
            raise Transient(event_id)

    return enrich


class Sink:
    def __init__(self, mode, *, partitions=3, guard=True, fence=True, dlq_unique=True, dedup="event_id"):
        self.mode, self.guard, self.fence = mode, guard, fence
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.executescript(SINK_DDL.format(dedup=dedup))
        self.db.executemany("insert into offsets values (?, 0)", [(p,) for p in range(partitions)])
        self.dlq = sqlite3.connect(":memory:", isolation_level=None)
        self.dlq.execute("create table dlq(event_id text, partition integer, source_offset integer)")
        if dlq_unique:
            self.dlq.execute("create unique index dlq_event on dlq(event_id)")

    def position(self, partition):
        return self.db.execute("select next from offsets where partition = ?", (partition,)).fetchone()[0]

    def dead_letter(self, m):
        self.dlq.execute("insert or ignore into dlq values (?, ?, ?)", (m.event_id, m.partition, m.offset))

    def apply(self, rows):
        changed = 0
        for m in rows:
            if self.mode == "state":
                sql, args = (GUARDED_UPSERT if self.guard else BLIND_UPSERT), (m.key, m.version, m.amount)
            elif self.mode == "totals":
                sql, args = INCREMENT, (m.key, m.amount)
            else:
                sql, args = FACT, (m.event_id, m.topic, m.partition, m.offset, m.amount)
            changed += self.db.execute(sql, args).rowcount
        return changed

    def write(self, partition, rows, *, expected_next, next_offset):
        self.db.execute("begin")
        changed = self.apply(rows)
        if self.fence and self.db.execute(FENCE, (next_offset, partition, expected_next)).rowcount == 0:
            self.db.execute("rollback")
            raise Fenced(f"partition {partition} moved past {expected_next}")
        self.db.execute("commit")
        return changed

    def replay(self, rows):
        self.db.execute("begin")
        changed = self.apply(rows)
        self.db.execute("commit")
        return changed

    def table(self, sql):
        return self.db.execute(sql).fetchall()


class DlqBreaker:
    def __init__(self, cap, window):
        self.cap, self.recent = cap, deque(maxlen=window)

    def observe(self, dead):
        self.recent.append(dead)
        if sum(self.recent) >= self.cap:
            raise BreakerOpen(f"{self.cap} dead letters in the last {len(self.recent)} records")


def dlq_cap(rate, window, false_trip=1e-6):
    mean = rate * window
    term = below = math.exp(-mean)
    count = 0
    while 1 - below >= false_trip:
        count += 1
        term *= mean / count
        below += term
    return count + 1


def consume(sink, log, *, group=None, batch_size=3, commit_first=False, crash=None, breaker=None, counts=None,
            enrich=None, dead_letter_on=()):
    group = {} if group is None else group
    counts = Counter() if counts is None else counts
    seen = Counter()

    def hit(point):
        seen[point] += 1
        if crash == (point, seen[point]):
            raise Crash(point)

    for partition, messages in enumerate(log):
        while True:
            start = sink.position(partition) if sink.fence else group.get(partition, 0)
            batch = messages[start:start + batch_size]
            if not batch:
                break
            next_offset = batch[-1].offset + 1
            if commit_first:
                group[partition] = next_offset
            rows = []
            for m in batch:
                counts["consumed"] += 1
                dead = m.poison
                try:
                    if enrich:
                        enrich(m)
                except dead_letter_on:
                    dead = True
                if dead:
                    sink.dead_letter(m)
                    counts["dead_lettered"] += 1
                else:
                    rows.append(m)
                if breaker:
                    breaker.observe(dead)
            hit("before_write")
            changed = sink.write(partition, rows, expected_next=start, next_offset=next_offset)
            counts["applied"] += changed
            counts["skipped"] += len(rows) - changed
            hit("after_write")
            if not sink.fence:
                group[partition] = next_offset
    return counts


def restart_after(crash, sink, log, **options):
    group = {}
    try:
        consume(sink, log, group=group, crash=crash, **options)
    except Crash:
        pass
    return consume(sink, log, group=group, **options)


def reconcile(db, source="source_scan", sink="facts", dlq="dlq", state=None, key="key", version="version"):
    def one(sql):
        return db.execute(sql).fetchone()[0]

    if state:
        return {
            "regressed": one(f"select count(*) from (select s.{key}, max(s.{version}) as top from {source} s "
                             f"where not exists (select 1 from {dlq} d where d.event_id = s.event_id) "
                             f"group by s.{key}) m left join {state} t on t.{key} = m.{key} "
                             f"where t.{version} is null or t.{version} < m.top"),
            "dlq_duplicated": one(f"select count(*) from (select event_id from {dlq} "
                                  f"group by event_id having count(*) > 1)"),
        }
    return {
        "lost": one(f"select count(distinct s.event_id) from {source} s "
                    f"where not exists (select 1 from {sink} k where k.event_id = s.event_id) "
                    f"and not exists (select 1 from {dlq} d where d.event_id = s.event_id)"),
        "duplicated": one(f"select count(*) from (select event_id from {sink} group by event_id having count(*) > 1)"),
        "dlq_duplicated": one(f"select count(*) from (select event_id from {dlq} "
                              f"group by event_id having count(*) > 1)"),
    }


def audit(sink, *logs):
    db = sink.db
    db.execute("create temp table if not exists source_scan(partition integer, source_offset integer, event_id text)")
    db.execute("create temp table if not exists dlq_copy(event_id text)")
    db.execute("delete from source_scan")
    db.execute("delete from dlq_copy")
    db.executemany("insert into source_scan values (?, ?, ?)",
                   [(m.partition, m.offset, m.event_id) for log in logs for part in log for m in part])
    db.executemany("insert into dlq_copy values (?)", sink.dlq.execute("select event_id from dlq").fetchall())
    return reconcile(db, dlq="dlq_copy")


def expected_totals(log):
    totals = Counter()
    for part in log:
        for m in part:
            if not m.poison:
                totals[m.key] += m.amount
    return totals


def overcount(sink, log):
    return sink.table("select coalesce(sum(amount), 0) from totals")[0][0] - sum(expected_totals(log).values())


def case_loss_on_crash(safe):
    log = orders_log()
    sink = Sink("facts", fence=False)
    restart_after(("before_write", 1), sink, log, commit_first=not safe)
    lost = audit(sink, log)["lost"]
    return {"ok": lost == 0, "lost": lost}


def case_duplicate_on_crash(safe):
    log = orders_log()
    sink = Sink("totals", fence=safe)
    restart_after(("after_write", 1), sink, log)
    extra = overcount(sink, log)
    return {"ok": extra == 0, "overcount": extra}


def case_zombie(safe):
    log = orders_log()
    sink = Sink("totals", fence=safe)
    stale = [m for m in log[1][:3] if not m.poison]
    group = {}
    consume(sink, log, group=group)
    fenced = False
    try:
        sink.write(1, stale, expected_next=0, next_offset=3)
    except Fenced:
        fenced = True
    extra = overcount(sink, log)
    return {"ok": extra == 0, "overcount": extra, "fenced": fenced}


def case_replay_regression(safe):
    log = orders_log()
    sink = Sink("state", guard=safe)
    consume(sink, log)
    fixed = [replace(m, poison=False) for part in log for m in part if m.poison]
    sink.replay(fixed)
    version = sink.table("select version from state where key = 'o-3'")[0][0]
    return {"ok": version == 3, "version": version}


def case_transient_dead_lettered(safe):
    log = orders_log(poison=())
    sink = Sink("facts")
    restart_after(None, sink, log, enrich=fail_once("e-05"), dead_letter_on=() if safe else (Transient,))
    parked = sink.dlq.execute("select count(*) from dlq").fetchone()[0]
    applied = sink.table("select count(*) from facts")[0][0]
    return {"ok": parked == 0 and applied == 12, "dead_lettered": parked, "applied": applied}


def case_dlq_duplicate(safe):
    log = orders_log()
    sink = Sink("state", dlq_unique=safe)
    restart_after(("before_write", 2), sink, log)
    rows = sink.dlq.execute("select count(*) from dlq where event_id = 'e-07'").fetchone()[0]
    return {"ok": rows == 1, "dlq_rows": rows}


def case_offset_dedup_key(safe):
    log, migrated = orders_log(), orders_log(partitions=4, topic="orders_v2")
    sink = Sink("facts", fence=False, dedup="event_id" if safe else "topic, partition, source_offset")
    consume(sink, log, group={})
    consume(sink, migrated, group={})
    duplicated = audit(sink, log, migrated)["duplicated"]
    return {"ok": duplicated == 0, "duplicated": duplicated}


def write_batch_once(sink, writer_id, batch_id, rows):
    last = sink.db.execute("select last_batch from writers where writer_id = ?", (writer_id,)).fetchone()
    if last and batch_id <= last[0]:
        return 0
    sink.db.execute("begin")
    sink.apply(rows)
    sink.db.execute("insert into writers values (?, ?) on conflict(writer_id) do update "
                    "set last_batch = excluded.last_batch", (writer_id, batch_id))
    sink.db.execute("commit")
    return len(rows)


def case_writer_id_reuse(safe):
    sink = Sink("facts")
    events = [m for part in orders_log(n=18, poison=()) for m in part]
    for batch_id in range(4):
        write_batch_once(sink, "job-ckpt-1", batch_id, events[3 * batch_id:3 * batch_id + 3])
    writer = "job-ckpt-2" if safe else "job-ckpt-1"
    for batch_id in range(2):
        write_batch_once(sink, writer, batch_id, events[12 + 3 * batch_id:15 + 3 * batch_id])
    lost = 18 - sink.table("select count(*) from facts")[0][0]
    return {"ok": lost == 0, "lost": lost}


def case_schema_break(safe):
    log = orders_log(n=1000, keys=1000, poison=[i for i in range(1000) if i % 10 < 3], partitions=1)
    sink = Sink("state", partitions=1)
    counts = Counter()
    breaker = DlqBreaker(dlq_cap(1e-4, 1000), 1000) if safe else None
    stopped = False
    try:
        consume(sink, log, breaker=breaker, counts=counts)
    except BreakerOpen:
        stopped = True
    return {"ok": stopped, "stopped": stopped, "consumed": counts["consumed"],
            "dead_lettered": counts["dead_lettered"]}


def windows(arrivals, *, partitions, window, lateness, idle_after=None):
    marks, last_seen = [None] * partitions, [0] * partitions
    watermark, counts, late = None, Counter(), []
    for now, partition, event_time in arrivals:
        start = event_time - event_time % window
        if watermark is not None and start + window <= watermark:
            late.append((now, partition, event_time))
        else:
            counts[start] += 1
        mark = event_time - lateness
        marks[partition] = mark if marks[partition] is None else max(marks[partition], mark)
        last_seen[partition] = now
        active = [marks[p] for p in range(partitions) if idle_after is None or now - last_seen[p] <= idle_after]
        if None not in active:
            watermark = min(active) if watermark is None else max(watermark, min(active))
    closed = {s: c for s, c in counts.items() if watermark is not None and s + window <= watermark}
    return closed, {s: c for s, c in counts.items() if s not in closed}, late


def case_idle_partition(safe):
    arrivals = [(t, p, t) for t in range(0, 600, 10) for p in (0, 1)] + [(600, 2, 15)]
    closed, still_open, late = windows(arrivals, partitions=3, window=60, lateness=30, idle_after=60 if safe else None)
    counted = sum(closed.values()) + sum(still_open.values()) + len(late)
    return {"ok": len(closed) > 0 and len(late) == 1, "closed": len(closed), "late": len(late),
            "counted": counted, "arrivals": len(arrivals)}


def time_lag(now, timestamps, committed):
    return now - timestamps[committed] if committed < len(timestamps) else 0


def case_dead_consumer_lag(safe):
    timestamps = [0, 10, 20, 30, 40] + (list(range(60, 601, 60)) if safe else [])
    lag = time_lag(600, timestamps, committed=5)
    return {"ok": lag > 0, "lag_s": lag}


def catch_up(ingest_per_s, replay_per_s, outage_s):
    if replay_per_s <= ingest_per_s:
        raise ValueError("replay throughput at or below ingest never drains the backlog")
    backlog = ingest_per_s * outage_s
    return backlog, backlog / (replay_per_s - ingest_per_s)


CASES = {name[len("case_"):]: fn for name, fn in globals().items() if name.startswith("case_")}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Delivery, replay and lateness drill.")
    sub = parser.add_subparsers(dest="command")
    rec = sub.add_parser("reconcile")
    rec.add_argument("db")
    rec.add_argument("--source", default="source_scan")
    rec.add_argument("--sink", default="facts")
    rec.add_argument("--dlq", default="dlq")
    rec.add_argument("--state")
    rec.add_argument("--key", default="key")
    rec.add_argument("--version", default="version")
    cap =sub.add_parser("dlq-cap")
    cap.add_argument("rate", type=float)
    cap.add_argument("window", type=int)
    drain = sub.add_parser("catch-up")
    drain.add_argument("ingest_per_s", type=float)
    drain.add_argument("replay_per_s", type=float)
    drain.add_argument("outage_s", type=float)
    args = parser.parse_args(argv)
    if args.command == "reconcile":
        db = sqlite3.connect(args.db)
        report = reconcile(db, args.source, args.sink, args.dlq, args.state, args.key, args.version)
        db.close()
        print(json.dumps(report))
        return 1 if any(report.values()) else 0
    if args.command == "dlq-cap":
        print(json.dumps({"cap": dlq_cap(args.rate, args.window), "window": args.window}))
        return 0
    if args.command == "catch-up":
        try:
            backlog, seconds = catch_up(args.ingest_per_s, args.replay_per_s, args.outage_s)
        except ValueError as error:
            print(json.dumps({"error": str(error)}))
            return 2
        print(json.dumps({"backlog": backlog, "drain_hours": round(seconds / 3600, 2)}))
        return 0
    healthy = True
    for name, case in CASES.items():
        safe, unsafe = case(True), case(False)
        as_expected = safe["ok"] and not unsafe["ok"]
        healthy &= as_expected
        print(json.dumps({"case": name, "as_expected": as_expected, "safe": safe, "unsafe": unsafe}))
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())
