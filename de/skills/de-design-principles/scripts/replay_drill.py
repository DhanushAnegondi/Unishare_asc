import sqlite3
import sys
from datetime import datetime, timedelta

FMT = "%Y-%m-%dT%H:%M:%SZ"
EPOCH = "1970-01-01T00:00:00Z"
LOOKBACK = timedelta(hours=2)
KEY_LIFETIME = timedelta(days=14)
PAGE_SIZE = 2

SCHEMA = """
CREATE TABLE src_orders (order_id INTEGER PRIMARY KEY, status TEXT NOT NULL, amount_cents INTEGER NOT NULL,
                         updated_at TEXT NOT NULL, row_version INTEGER NOT NULL DEFAULT 0);
CREATE TABLE version_seq (n INTEGER NOT NULL);
INSERT INTO version_seq VALUES (0);
CREATE TRIGGER src_orders_insert_version AFTER INSERT ON src_orders WHEN NEW.row_version = 0
BEGIN UPDATE version_seq SET n = n + 1; UPDATE src_orders SET row_version = (SELECT n FROM version_seq) WHERE order_id = NEW.order_id; END;
CREATE TRIGGER src_orders_update_version AFTER UPDATE OF status, amount_cents ON src_orders
BEGIN UPDATE version_seq SET n = n + 1; UPDATE src_orders SET row_version = (SELECT n FROM version_seq) WHERE order_id = OLD.order_id; END;
CREATE TABLE batches (batch_id TEXT PRIMARY KEY, snapshot_seq INTEGER NOT NULL UNIQUE, window_end TEXT NOT NULL,
                      control_rows INTEGER, control_cents INTEGER);
CREATE TABLE raw_orders (batch_id TEXT NOT NULL, source_row INTEGER NOT NULL, order_id INTEGER NOT NULL,
                         status TEXT NOT NULL, amount_cents INTEGER NOT NULL, updated_at TEXT NOT NULL,
                         row_version INTEGER NOT NULL, PRIMARY KEY (batch_id, source_row));
CREATE TABLE raw_keys (batch_id TEXT NOT NULL, order_id INTEGER NOT NULL, PRIMARY KEY (batch_id, order_id));
CREATE TABLE silver_orders (order_id INTEGER PRIMARY KEY, status TEXT NOT NULL, amount_cents INTEGER NOT NULL,
                            updated_at TEXT NOT NULL, row_version INTEGER NOT NULL,
                            is_deleted INTEGER NOT NULL DEFAULT 0, batch_id TEXT NOT NULL);
CREATE TABLE silver_state (applied_snapshot INTEGER NOT NULL);
INSERT INTO silver_state VALUES (0);
CREATE TABLE load_checkpoint (hwm TEXT NOT NULL);
INSERT INTO load_checkpoint VALUES ('2026-11-01T00:00:00Z');
CREATE TABLE daily_totals (day TEXT NOT NULL, orders INTEGER NOT NULL, cents INTEGER NOT NULL);
CREATE TABLE idempotency_keys (key TEXT PRIMARY KEY, sent_on TEXT NOT NULL);
CREATE TABLE external_messages (order_id INTEGER NOT NULL, status TEXT NOT NULL);
"""

EXTRACT = ("SELECT order_id, status, amount_cents, updated_at, row_version FROM src_orders"
           " WHERE updated_at >= ? AND updated_at < ?")
PAGE_ORDER = " ORDER BY updated_at, order_id LIMIT ?"


class WorkerKilled(Exception):
    pass


class ReplayTooOld(Exception):
    pass


class DrillFailed(AssertionError):
    pass


def expect(condition, message):
    if not condition:
        raise DrillFailed(message)


def iso(ts):
    return ts.strftime(FMT)


def parse(text):
    return datetime.strptime(text, FMT)


def day(n):
    return f"2026-11-{n:02d}T00:00:00Z"


def connect():
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.executescript(SCHEMA)
    return db


def source(db, rows):
    db.executemany("INSERT INTO src_orders (order_id, status, amount_cents, updated_at) VALUES (?, ?, ?, ?)", rows)


def change(db, order_id, updated_at, **values):
    assignments = ", ".join(f"{column} = ?" for column in values)
    db.execute(f"UPDATE src_orders SET {assignments}, updated_at = ? WHERE order_id = ?",
               (*values.values(), updated_at, order_id))


def extract(db, window_start, window_end):
    rows = []
    page = db.execute(EXTRACT + PAGE_ORDER, (window_start, window_end, PAGE_SIZE)).fetchall()
    while page:
        rows += page
        last_ts, last_id = page[-1][3], page[-1][0]
        page = db.execute(EXTRACT + " AND (updated_at, order_id) > (?, ?)" + PAGE_ORDER,
                          (window_start, window_end, last_ts, last_id, PAGE_SIZE)).fetchall()
    return rows


def land(db, batch_id, window_start, window_end):
    db.execute("BEGIN IMMEDIATE")
    rows = extract(db, window_start, window_end)
    claimed = db.execute("INSERT OR IGNORE INTO batches (batch_id, snapshot_seq, window_end)"
                         " SELECT ?, coalesce(max(snapshot_seq), 0) + 1, ? FROM batches",
                         (batch_id, window_end)).rowcount
    if claimed:
        db.executemany("INSERT INTO raw_orders VALUES (?, ?, ?, ?, ?, ?, ?)",
                       [(batch_id, n, *row) for n, row in enumerate(rows)])
        db.execute("INSERT INTO raw_keys SELECT ?, order_id FROM src_orders", (batch_id,))
        db.execute("UPDATE batches SET (control_rows, control_cents) ="
                   " (SELECT count(*), coalesce(sum(amount_cents), 0) FROM src_orders WHERE updated_at < ?)"
                   " WHERE batch_id = ?", (window_end, batch_id))
    db.execute("COMMIT")


def merge(db, batch_id):
    db.execute("BEGIN IMMEDIATE")
    (snapshot,) = db.execute("SELECT snapshot_seq FROM batches WHERE batch_id = ?", (batch_id,)).fetchone()
    (applied,) = db.execute("SELECT applied_snapshot FROM silver_state").fetchone()
    db.execute("""
        INSERT INTO silver_orders (order_id, status, amount_cents, updated_at, row_version, batch_id)
        SELECT order_id, status, amount_cents, updated_at, row_version, batch_id FROM (
            SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY row_version DESC, source_row DESC) AS pick
            FROM raw_orders WHERE batch_id = ?) WHERE pick = 1
        ON CONFLICT (order_id) DO UPDATE SET
            status = excluded.status, amount_cents = excluded.amount_cents, updated_at = excluded.updated_at,
            row_version = excluded.row_version, is_deleted = 0, batch_id = excluded.batch_id
        WHERE excluded.row_version > silver_orders.row_version
    """, (batch_id,))
    if snapshot > applied:
        db.execute("UPDATE silver_orders SET is_deleted = 1 WHERE is_deleted = 0 AND order_id NOT IN"
                   " (SELECT order_id FROM raw_keys WHERE batch_id = ?)", (batch_id,))
        db.execute("UPDATE silver_state SET applied_snapshot = ?", (snapshot,))
    db.execute("COMMIT")


def advance(db, window_end):
    db.execute("UPDATE load_checkpoint SET hwm = max(hwm, ?)", (window_end,))


def run(db, start, end, *, extract_version=1, full=False, crash_before_checkpoint=False):
    batch_id = f"orders/{start}/{end}/v{extract_version}"
    (hwm,) = db.execute("SELECT hwm FROM load_checkpoint").fetchone()
    window_start = EPOCH if full else iso(min(parse(hwm), parse(start)) - LOOKBACK)
    land(db, batch_id, window_start, end)
    merge(db, batch_id)
    if crash_before_checkpoint:
        raise WorkerKilled(batch_id)
    advance(db, end)
    return batch_id


def reconcile(db, batch_id):
    control_rows, control_cents = db.execute("SELECT control_rows, control_cents FROM batches WHERE batch_id = ?",
                                             (batch_id,)).fetchone()
    rows, cents = db.execute("SELECT count(*), coalesce(sum(amount_cents), 0) FROM silver_orders"
                             " WHERE is_deleted = 0").fetchone()
    return control_rows - rows, control_cents - cents


def publish_daily_totals(db, days, crash_after=None):
    for n, publish_day in enumerate(days):
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM daily_totals WHERE day = ?", (publish_day,))
        db.execute("INSERT INTO daily_totals SELECT ?, count(*), coalesce(sum(amount_cents), 0) FROM silver_orders"
                   " WHERE is_deleted = 0 AND substr(updated_at, 1, 10) = ?", (publish_day, publish_day))
        db.execute("COMMIT")
        if crash_after == n:
            raise WorkerKilled(publish_day)


def notify(db, batch_id, window_end, run_on):
    if parse(run_on) - parse(window_end) > KEY_LIFETIME:
        raise ReplayTooOld(batch_id)
    db.execute("BEGIN IMMEDIATE")
    db.execute("DELETE FROM idempotency_keys WHERE sent_on < ?", (iso(parse(run_on) - KEY_LIFETIME),))
    changed = db.execute("SELECT order_id, status, row_version FROM silver_orders WHERE batch_id = ?",
                         (batch_id,)).fetchall()
    for order_id, status, version in changed:
        key = f"crm:{order_id}:{status}:{version}"
        if db.execute("INSERT OR IGNORE INTO idempotency_keys VALUES (?, ?)", (key, run_on)).rowcount:
            db.execute("INSERT INTO external_messages VALUES (?, ?)", (order_id, status))
    db.execute("COMMIT")


def silver(db):
    return db.execute("SELECT * FROM silver_orders ORDER BY order_id").fetchall()


def live(db):
    return db.execute("SELECT order_id, status, amount_cents, row_version FROM silver_orders"
                      " WHERE is_deleted = 0 ORDER BY order_id").fetchall()


def live_ids(db):
    return [row[0] for row in live(db)]


def state(db, order_id):
    return db.execute("SELECT status, amount_cents FROM silver_orders WHERE order_id = ? AND is_deleted = 0",
                      (order_id,)).fetchone()


def hwm(db):
    return db.execute("SELECT hwm FROM load_checkpoint").fetchone()[0]


def rebuild(db, end):
    clean = connect()
    clean.executemany("INSERT INTO src_orders VALUES (?, ?, ?, ?, ?)", db.execute("SELECT * FROM src_orders"))
    run(clean, day(1), end, full=True)
    return live(clean)


def seeded():
    db = connect()
    source(db, [(1, "placed", 1000, "2026-11-20T09:00:00Z"), (2, "placed", 2500, "2026-11-20T23:59:59Z")])
    run(db, day(20), day(21))
    source(db, [(3, "placed", 700, "2026-11-21T10:00:00Z")])
    run(db, day(21), day(22))
    return db


def case_rerun_is_noop():
    db = seeded()
    before = silver(db)
    run(db, day(21), day(22))
    expect(silver(db) == before, "rerunning the 21st changed silver")


def case_reextract_is_noop():
    db = seeded()
    before = silver(db)
    run(db, day(20), day(21), extract_version=2)
    expect(silver(db) == before, "a re-extract under a new batch id rewrote unchanged rows")


def case_late_commit_inside_lookback_lands():
    db = seeded()
    change(db, 1, "2026-11-21T23:40:00Z", status="shipped")
    run(db, day(22), day(23))
    expect(state(db, 1) == ("shipped", 1000), "a commit stamped 20 minutes before the last interval end was missed")


def case_loss_beyond_lookback_is_caught_by_reconciliation():
    db = seeded()
    change(db, 1, "2026-11-21T12:00:00Z", amount_cents=1100)
    batch = run(db, day(22), day(23))
    expect(reconcile(db, batch) == (0, 100), f"reconciliation missed the lost update: {reconcile(db, batch)}")
    correction = run(db, day(22), day(23), extract_version=2, full=True)
    expect(reconcile(db, correction) == (0, 0) and state(db, 1) == ("placed", 1100), "the correction run did not converge")


def case_crash_before_checkpoint_converges():
    db = seeded()
    change(db, 3, "2026-11-22T08:00:00Z", status="refunded")
    try:
        run(db, day(22), day(23), crash_before_checkpoint=True)
    except WorkerKilled:
        pass
    expect(hwm(db) == day(22), "the checkpoint moved before the retry")
    run(db, day(22), day(23))
    expect(hwm(db) == day(23) and state(db, 3) == ("refunded", 700), "the retry did not converge")
    expect(live(db) == rebuild(db, day(23)), "the retried load differs from a full rebuild")


def case_crash_then_next_interval_loads_the_failed_window():
    db = seeded()
    change(db, 3, "2026-11-22T08:00:00Z", status="refunded")
    try:
        run(db, day(22), day(23), crash_before_checkpoint=True)
    except WorkerKilled:
        pass
    run(db, day(23), day(24))
    expect(state(db, 3) == ("refunded", 700), f"order 3 after the next interval: {state(db, 3)}")


def case_replay_of_an_old_batch_keeps_newer_rows():
    db = seeded()
    change(db, 1, "2026-11-22T09:00:00Z", status="shipped")
    run(db, day(22), day(23))
    before = silver(db)
    run(db, day(20), day(21))
    expect(silver(db) == before, "replaying the 20th let an older version overwrite a newer one")
    expect(hwm(db) == day(23), "replaying the 20th moved the checkpoint back")


def case_skipped_runs_are_covered():
    db = seeded()
    source(db, [(4, "placed", 400, "2026-11-22T12:00:00Z")])
    run(db, day(23), day(24))
    expect(4 in live_ids(db), "the row from the skipped 22nd never landed")


def case_interleaved_writers_keep_the_final_row():
    db = seeded()
    change(db, 1, "2026-11-22T23:55:00Z", status="cancelled")
    run(db, day(22), day(23))
    change(db, 1, "2026-11-22T23:50:00Z", amount_cents=900)
    run(db, day(23), day(24))
    expect(state(db, 1) == ("cancelled", 900), f"silver kept {state(db, 1)}, the source holds ('cancelled', 900)")


def case_hard_delete_reaches_silver():
    db = seeded()
    db.execute("DELETE FROM src_orders WHERE order_id = 2")
    batch = run(db, day(22), day(23))
    expect(2 not in live_ids(db), "the deleted order is still live in silver")
    expect(reconcile(db, batch) == (0, 0), "reconciliation shows a delta after the delete")


def case_reinserted_key_after_delete_lands():
    db = seeded()
    db.execute("DELETE FROM src_orders WHERE order_id = 2")
    run(db, day(22), day(23))
    source(db, [(2, "placed", 3100, "2026-11-23T10:00:00Z")])
    run(db, day(23), day(24))
    expect(state(db, 2) == ("placed", 3100), f"order 2 after the re-insert: {state(db, 2)}")
    expect(live(db) == rebuild(db, day(24)), "silver differs from a full rebuild after the re-insert")


def case_replay_neither_resurrects_nor_deletes():
    db = seeded()
    db.execute("DELETE FROM src_orders WHERE order_id = 2")
    run(db, day(22), day(23))
    before = silver(db)
    run(db, day(20), day(21))
    expect(silver(db) == before, "replaying the 20th resurrected order 2 or deleted order 3")


def case_future_dated_row_does_not_hide_skipped_days():
    db = seeded()
    source(db, [(4, "placed", 400, "2099-01-01T00:00:00Z")])
    run(db, day(22), day(23))
    source(db, [(5, "placed", 500, "2026-11-23T12:00:00Z")])
    run(db, day(25), day(26))
    expect(5 in live_ids(db), "a 2099 stamp moved the checkpoint and the skipped 23rd was never read")
    expect(hwm(db) == day(26), f"checkpoint {hwm(db)} is not the interval end")


def case_equal_timestamps_across_a_page_boundary():
    db = connect()
    source(db, [(n, "placed", 100 * n, "2026-11-20T09:00:00Z") for n in (1, 2, 3)])
    run(db, day(20), day(21))
    expect(live_ids(db) == [1, 2, 3], f"keyset paging over a tied timestamp kept {live_ids(db)}")


def case_full_rebuild_equals_incremental():
    db = seeded()
    change(db, 1, "2026-11-21T23:40:00Z", status="shipped")
    db.execute("DELETE FROM src_orders WHERE order_id = 2")
    source(db, [(4, "placed", 400, "2026-11-22T12:00:00Z")])
    run(db, day(22), day(23))
    change(db, 4, "2026-11-22T23:50:00Z", amount_cents=450)
    run(db, day(23), day(24))
    expect(live(db) == rebuild(db, day(24)), "the incremental history differs from a full rebuild")


def case_retry_replaces_what_the_attempt_wrote():
    days = ["2026-11-20", "2026-11-21"]
    db = seeded()
    try:
        publish_daily_totals(db, days, crash_after=0)
    except WorkerKilled:
        pass
    publish_daily_totals(db, days)
    clean = seeded()
    publish_daily_totals(clean, days)
    query = "SELECT * FROM daily_totals ORDER BY day"
    expect(db.execute(query).fetchall() == clean.execute(query).fetchall(), "the retry doubled a committed partition")


def case_replay_past_the_key_lifetime_is_refused():
    db = seeded()
    batch = f"orders/{day(21)}/{day(22)}/v1"
    notify(db, batch, day(22), "2026-11-22T01:00:00Z")
    sent = db.execute("SELECT count(*) FROM external_messages").fetchone()
    notify(db, batch, day(22), "2026-11-23T01:00:00Z")
    expect(db.execute("SELECT count(*) FROM external_messages").fetchone() == sent, "a replay inside the key lifetime sent twice")
    try:
        notify(db, batch, day(22), "2026-12-20T01:00:00Z")
        refused = False
    except ReplayTooOld:
        refused = True
    expect(refused, "a replay older than the key lifetime ran against the external system")
    expect(db.execute("SELECT count(*) FROM external_messages").fetchone() == sent, "the old replay sent again")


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
