import sqlite3
import sys

PLACEHOLDER = "__debezium_unavailable_value"
DECODED_OPS = ("c", "r", "u", "d")

SCHEMA = """
CREATE TABLE bronze (order_id INTEGER NOT NULL, op TEXT NOT NULL, source_lsn INTEGER NOT NULL,
                     topic_partition INTEGER NOT NULL, kafka_offset INTEGER NOT NULL, ts_ms INTEGER NOT NULL,
                     status TEXT, notes TEXT, batch_id TEXT NOT NULL);
CREATE TABLE silver (order_id INTEGER PRIMARY KEY, status TEXT, notes TEXT, notes_missing INTEGER NOT NULL,
                     is_deleted INTEGER NOT NULL, source_lsn INTEGER NOT NULL);
"""

HELD = ("topic_partition NOT IN (SELECT topic_partition FROM bronze WHERE batch_id GLOB :batch"
        " AND op NOT IN ('c', 'r', 'u', 'd'))")

APPLY = f"""
WITH latest AS (
    SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY source_lsn DESC) AS rn
    FROM bronze WHERE batch_id GLOB :batch AND {HELD}
),
real_notes AS (
    SELECT order_id, notes, row_number() OVER (PARTITION BY order_id ORDER BY source_lsn DESC) AS pick
    FROM bronze WHERE batch_id GLOB :batch AND notes IS NOT :placeholder AND {HELD}
)
INSERT INTO silver (order_id, status, notes, notes_missing, is_deleted, source_lsn)
SELECT l.order_id, l.status,
       CASE WHEN l.notes IS NOT :placeholder THEN l.notes WHEN n.order_id IS NOT NULL THEN n.notes END,
       l.notes IS :placeholder AND n.order_id IS NULL,
       l.op = 'd', l.source_lsn
FROM latest AS l LEFT JOIN real_notes AS n ON n.order_id = l.order_id AND n.pick = 1
WHERE l.rn = 1
ON CONFLICT (order_id) DO UPDATE SET
    status = CASE WHEN excluded.is_deleted THEN silver.status ELSE excluded.status END,
    notes = CASE WHEN excluded.is_deleted OR excluded.notes_missing THEN silver.notes ELSE excluded.notes END,
    notes_missing = CASE WHEN excluded.is_deleted OR excluded.notes_missing THEN silver.notes_missing ELSE 0 END,
    is_deleted = excluded.is_deleted,
    source_lsn = excluded.source_lsn
WHERE excluded.source_lsn > silver.source_lsn
"""


class PartitionStopped(Exception):
    pass


class DrillFailed(AssertionError):
    pass


class CountMismatch(DrillFailed):
    pass


def expect(condition, message):
    if not condition:
        raise DrillFailed(message)


def connect():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    return db


def land(db, batch_id, events):
    db.executemany("INSERT INTO bronze VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(*event, batch_id) for event in events])


def apply(db, batch):
    held = sorted(p for (p,) in db.execute("SELECT DISTINCT topic_partition FROM bronze WHERE batch_id GLOB ?"
                                           " AND op NOT IN (?, ?, ?, ?)", (batch, *DECODED_OPS)))
    events = db.execute("SELECT count(*), count(DISTINCT order_id) FROM bronze WHERE batch_id GLOB ?", (batch,)).fetchone()
    before = db.total_changes
    with db:
        db.execute(APPLY, {"batch": batch, "placeholder": PLACEHOLDER})
    written = db.total_changes - before
    if held:
        raise PartitionStopped(f"partitions {held} hold undecodable events in {batch}")
    return {"events": events[0], "keys": events[1], "written": written, "skipped_older": events[1] - written}


def state(db, order_id):
    return db.execute("SELECT status, notes, notes_missing, is_deleted, source_lsn FROM silver WHERE order_id = ?",
                      (order_id,)).fetchone()


def silver(db):
    return db.execute("SELECT * FROM silver ORDER BY order_id").fetchall()


def report(db):
    (keys,) = db.execute("SELECT count(DISTINCT order_id) FROM bronze").fetchone()
    live, deleted, missing = db.execute("SELECT count(*) FILTER (WHERE NOT is_deleted), count(*) FILTER (WHERE is_deleted),"
                                        " count(*) FILTER (WHERE notes_missing) FROM silver").fetchone()
    if keys != live + deleted:
        raise CountMismatch(f"{keys} keys read, {live} live and {deleted} deleted")
    return {"live": live, "deleted": deleted, "notes_missing": missing}


def history(db):
    for (batch,) in db.execute("SELECT DISTINCT batch_id FROM bronze ORDER BY batch_id").fetchall():
        apply(db, batch)
    return db


def orders_history():
    db = connect()
    land(db, "b1", [
        (1, "r", 100, 0, 0, 1_000, "placed", "vip"),
        (2, "c", 110, 1, 0, 1_010, "placed", "long note"),
        (2, "u", 120, 1, 1, 1_020, "paid", PLACEHOLDER),
        (2, "u", 120, 1, 1, 1_020, "paid", PLACEHOLDER),
    ])
    land(db, "b2", [
        (1, "d", 130, 0, 1, 1_030, None, None),
        (3, "d", 140, 2, 0, 1_040, None, None),
    ])
    land(db, "b3", [
        (1, "c", 150, 0, 2, 1_050, "placed", None),
        (3, "c", 135, 2, 1, 1_035, "placed", "n"),
        (2, "u", 160, 1, 2, 1_060, "shipped", PLACEHOLDER),
    ])
    land(db, "b4", [
        (1, "u", 125, 0, 3, 1_025, "paid", "stale"),
    ])
    return db


EXPECTED_HISTORY = [
    (1, "placed", None, 0, 0, 150),
    (2, "shipped", "long note", 0, 0, 160),
    (3, None, None, 0, 1, 140),
]


def case_batches_converge():
    db = history(orders_history())
    expect(silver(db) == EXPECTED_HISTORY, f"silver after four batches: {silver(db)}")


def case_redelivery_is_a_noop():
    db = history(orders_history())
    for batch in ("b1", "b2", "b3", "b4"):
        apply(db, batch)
    expect(silver(db) == EXPECTED_HISTORY, "redelivering every batch changed silver")


def case_rebuild_from_bronze_equals_incremental():
    db = orders_history()
    apply(db, "*")
    expect(silver(db) == EXPECTED_HISTORY, f"one-batch rebuild differs: {silver(db)}")


def case_delete_then_older_update_stays_deleted():
    db = history(orders_history())
    land(db, "b5", [(1, "d", 170, 0, 4, 1_070, None, None)])
    apply(db, "b5")
    land(db, "b6", [(1, "u", 165, 0, 5, 1_065, "refunded", "late")])
    apply(db, "b6")
    expect(state(db, 1)[3] == 1, "an older update redelivered after the delete resurrected order 1")


def case_tie_on_event_time_goes_to_the_higher_log_position():
    db = connect()
    land(db, "b1", [
        (7, "u", 200, 3, 50, 5_000, "cancelled", "a"),
        (7, "u", 210, 9, 4, 5_000, "paid", "a"),
    ])
    apply(db, "b1")
    expect(state(db, 7)[:2] == ("paid", "a"), f"timestamp tie resolved to {state(db, 7)}")


def case_reemitted_event_with_a_later_timestamp_does_not_win():
    db = connect()
    land(db, "b1", [
        (9, "u", 400, 1, 10, 7_000, "paid", "a"),
        (9, "u", 410, 1, 11, 7_100, "shipped", "a"),
        (9, "u", 400, 1, 12, 9_000, "paid", "a"),
    ])
    apply(db, "b1")
    expect(state(db, 9)[0] == "shipped", f"a re-emitted older event won: {state(db, 9)}")


def case_moved_partition_offsets_do_not_order_events():
    db = connect()
    land(db, "b1", [
        (8, "c", 300, 2, 900, 6_000, "placed", "x"),
        (8, "u", 320, 8, 3, 6_200, "shipped", "x"),
    ])
    apply(db, "b1")
    expect(state(db, 8)[0] == "shipped", f"the repartitioned key kept {state(db, 8)}")


def case_placeholder_keeps_the_last_real_value():
    db = history(orders_history())
    expect(state(db, 2)[1] == "long note", f"order 2 notes: {state(db, 2)[1]!r}")
    expect(db.execute("SELECT count(*) FROM silver WHERE notes = ?", (PLACEHOLDER,)).fetchone() == (0,), "placeholder stored")


def case_first_event_placeholder_is_marked_missing():
    db = connect()
    land(db, "b1", [(9, "u", 400, 4, 10, 7_000, "paid", PLACEHOLDER)])
    apply(db, "b1")
    expect(state(db, 9) == ("paid", None, 1, 0, 400), f"a first-event placeholder became {state(db, 9)}")


def case_undecodable_event_stops_the_partition():
    db = connect()
    land(db, "b1", [(5, "c", 500, 1, 20, 8_000, "placed", "old")])
    apply(db, "b1")
    land(db, "b2", [(5, "u?", 510, 1, 21, 8_100, "placed", "gift wrap"), (5, "u", 520, 1, 22, 8_200, "paid", PLACEHOLDER),
                    (6, "c", 530, 2, 5, 8_300, "placed", "n")])
    stopped = False
    try:
        apply(db, "b2")
    except PartitionStopped:
        stopped = True
    expect(stopped and state(db, 5)[:2] == ("placed", "old"), f"skipping the bad event left {state(db, 5)}")
    expect(state(db, 6) is not None, "the other partition stopped with the bad one")
    db.execute("UPDATE bronze SET op = 'u' WHERE op = 'u?'")
    apply(db, "b2")
    expect(state(db, 5)[:2] == ("paid", "gift wrap"), f"after the fix: {state(db, 5)}")


def case_a_held_partition_fails_the_count_identity():
    db = connect()
    land(db, "b1", [(5, "u?", 510, 1, 21, 8_100, "placed", "x"), (6, "c", 530, 2, 5, 8_300, "placed", "n")])
    try:
        apply(db, "b1")
    except PartitionStopped:
        pass
    try:
        report(db)
        failed = False
    except CountMismatch:
        failed = True
    expect(failed, "a key held back by a stopped partition passed the count identity")


def case_report_counts_what_was_written_and_skipped():
    db = history(orders_history())
    counts = apply(db, "b4")
    expect(counts == {"events": 1, "keys": 1, "written": 0, "skipped_older": 1}, f"report {counts}")
    expect(report(db) == {"live": 2, "deleted": 1, "notes_missing": 0}, f"report {report(db)}")


CASES = {name: fn for name, fn in list(globals().items()) if name.startswith("case_")}


def main(names):
    failed = 0
    for name in names or CASES:
        try:
            CASES[name]()
            print(f"pass {name}")
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {type(error).__name__}: {error}")
    print(f"{len(names or CASES) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
