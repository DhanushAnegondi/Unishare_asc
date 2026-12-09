import threading
import time
from collections import Counter
from datetime import date, datetime

import pytest
from conftest import PRODUCTION, fact, run
from load_orders import load_day

D1 = date(2026, 11, 2)
D2 = date(2026, 11, 3)
FOREVER = datetime(9999, 12, 31)
ACCOUNTS = [("T1", "A1"), ("T1", "A2"), ("T2", "A1"), ("T2", "A3")]
SEGMENTS = [
    ("T1", "A1", "retail", datetime(2026, 1, 1), datetime(2026, 11, 2, 12)),
    ("T1", "A1", "enterprise", datetime(2026, 11, 2, 12), FOREVER),
    ("T1", "A2", "smb", datetime(2026, 1, 1), FOREVER),
    ("T2", "A1", "wholesale", datetime(2026, 1, 1), FOREVER),
]


def event(order_id, tenant, account, cents, at, updated=None, seq=1, op="I"):
    return (order_id, tenant, account, cents, at, updated or at, seq, op)


AT_MIDNIGHT = event("O1", "T1", "A1", 1000, datetime(2026, 11, 2, 0, 0, 0))
NOON = event("O2", "T1", "A1", 2000, datetime(2026, 11, 2, 12, 0, 0))
LAST_MICROSECOND = event("O3", "T1", "A2", 3000, datetime(2026, 11, 2, 23, 59, 59, 999999))
NEXT_MIDNIGHT = event("O4", "T2", "A1", 4000, datetime(2026, 11, 3, 0, 0, 0))
SAME_ACCOUNT_OTHER_TENANT = event("O5", "T2", "A1", 5000, datetime(2026, 11, 2, 8))
UNKNOWN_ACCOUNT = event("O6", "T1", "A9", 6000, datetime(2026, 11, 2, 9))
WIDE_AMOUNT = event("O7", "T2", "A3", 3_000_000_000, datetime(2026, 11, 2, 10))
ONE_MICROSECOND_APART = [
    event("O8", "T1", "A2", 800, datetime(2026, 11, 2, 10), datetime(2026, 11, 2, 10, 0, 0, 2), seq=1),
    event("O8", "T1", "A2", 900, datetime(2026, 11, 2, 10), datetime(2026, 11, 2, 10, 0, 0, 1), seq=2),
]
TIE_ON_UPDATED_AT = [
    event("O9", "T1", "A2", 700, datetime(2026, 11, 2, 11), seq=3),
    event("O9", "T1", "A2", 750, datetime(2026, 11, 2, 11), seq=4),
]
INSERTED = event("O10", "T1", "A1", 100, datetime(2026, 11, 2, 13), seq=1)
DELETED = event("O10", "T1", "A1", 100, datetime(2026, 11, 2, 13), datetime(2026, 11, 2, 14), seq=2, op="D")
LATE_ARRIVAL = event("O11", "T1", "A2", 1100, datetime(2026, 11, 2, 15))
DAY_ONE = [
    AT_MIDNIGHT, NOON, LAST_MICROSECOND, NEXT_MIDNIGHT, SAME_ACCOUNT_OTHER_TENANT, UNKNOWN_ACCOUNT, WIDE_AMOUNT,
    *ONE_MICROSECOND_APART, *TIE_ON_UPDATED_AT, INSERTED, DELETED,
]
DAY_ONE_FACT = Counter([
    (D1, "O1", "T1", "A1", "retail", 1000),
    (D1, "O2", "T1", "A1", "enterprise", 2000),
    (D1, "O3", "T1", "A2", "smb", 3000),
    (D1, "O5", "T2", "A1", "wholesale", 5000),
    (D1, "O7", "T2", "A3", "unknown", 3_000_000_000),
    (D1, "O8", "T1", "A2", "smb", 800),
    (D1, "O9", "T1", "A2", "smb", 750),
])
DAY_TWO_FACT = Counter([(D2, "O4", "T2", "A1", "wholesale", 4000)])


def seeded(db, events, accounts=ACCOUNTS, segments=SEGMENTS):
    db.insert("accounts", accounts)
    db.insert("customer_segments", segments)
    db.insert("stg_order_events", events)
    return db


def load(db, day, conn=None):
    load_day(conn or db.conn, day, db.paramstyle)


class Proxy:
    def __init__(self, conn):
        self.conn = conn

    def __getattr__(self, name):
        return getattr(self.conn, name)


class LostAck(Proxy):
    def commit(self):
        self.conn.commit()
        raise ConnectionResetError("commit acknowledgement lost")


def refuse_insert(sql):
    if sql.lstrip().startswith("insert"):
        raise TimeoutError("statement timeout")


class InsertFails:
    def __init__(self, target):
        self.target = target

    def __getattr__(self, name):
        return getattr(self.target, name)

    def execute(self, sql, params=()):
        refuse_insert(sql)
        return self.target.execute(sql, params)

    def executemany(self, sql, rows):
        refuse_insert(sql)
        return self.target.executemany(sql, rows)


class FailingInsert(Proxy):
    def cursor(self):
        return InsertFails(self.conn.cursor())

    def execute(self, sql, params=()):
        return InsertFails(self.conn).execute(sql, params)

    def executemany(self, sql, rows):
        return InsertFails(self.conn).executemany(sql, rows)

class CommitWhenSecondRunWaits(Proxy):
    def __init__(self, conn, second, waiting):
        super().__init__(conn)
        self.second = second
        self.waiting = waiting

    def commit(self):
        self.second.start()
        deadline = time.monotonic() + 20
        while self.second.is_alive() and not self.waiting() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.conn.commit()


def test_one_day_loads_the_latest_live_version_of_each_known_order(db):
    load(seeded(db, DAY_ONE), D1)
    assert fact(db) == DAY_ONE_FACT


def test_rows_on_both_interval_bounds_land_in_the_right_day(db):
    seeded(db, [AT_MIDNIGHT, NOON, LAST_MICROSECOND, NEXT_MIDNIGHT])
    load(db, D1)
    load(db, D2)
    assert fact(db, D1) == Counter([(D1, "O1", "T1", "A1", "retail", 1000), (D1, "O2", "T1", "A1", "enterprise", 2000),
                                    (D1, "O3", "T1", "A2", "smb", 3000)])
    assert fact(db, D2) == DAY_TWO_FACT


def test_the_segment_in_force_at_the_event_instant_is_used(db):
    seeded(db, [event("O20", "T1", "A1", 10, datetime(2026, 11, 2, 11, 59, 59, 999999)),
                event("O21", "T1", "A1", 20, datetime(2026, 11, 2, 12))])
    load(db, D1)
    assert fact(db) == Counter([(D1, "O20", "T1", "A1", "retail", 10), (D1, "O21", "T1", "A1", "enterprise", 20)])


@pytest.mark.parametrize("order", ["forward", "reversed"])
def test_a_tie_on_updated_at_resolves_by_ingest_seq_in_either_load_order(db, order):
    load(seeded(db, TIE_ON_UPDATED_AT if order == "forward" else TIE_ON_UPDATED_AT[::-1]), D1)
    assert fact(db) == Counter([(D1, "O9", "T1", "A2", "smb", 750)])


def test_versions_one_microsecond_apart_keep_the_later_one(db):
    load(seeded(db, ONE_MICROSECOND_APART), D1)
    assert fact(db) == Counter([(D1, "O8", "T1", "A2", "smb", 800)])


def test_a_delete_removes_an_order_published_by_an_earlier_run(db):
    seeded(db, [INSERTED])
    load(db, D1)
    assert fact(db) == Counter([(D1, "O10", "T1", "A1", "enterprise", 100)])
    db.insert("stg_order_events", [DELETED])
    load(db, D1)
    assert fact(db) == Counter()


def test_a_rerun_of_the_same_day_leaves_the_same_rows(db):
    load(seeded(db, DAY_ONE), D1)
    load(db, D1)
    assert fact(db) == DAY_ONE_FACT


def test_a_retry_after_a_lost_commit_acknowledgement_loads_the_day_once(db):
    seeded(db, DAY_ONE)
    with pytest.raises(ConnectionResetError):
        load(db, D1, LostAck(db.conn))
    load(db, D1)
    assert fact(db) == DAY_ONE_FACT


def test_a_backfill_rewrites_its_day_equals_a_clean_build_and_leaves_the_next_day_alone(db):
    seeded(db, DAY_ONE)
    load(db, D1)
    load(db, D2)
    untouched = db.rows("select order_id, loaded_at from fct_orders where order_id = 'O4'")
    db.insert("stg_order_events", [LATE_ARRIVAL])
    load(db, D1)
    assert db.rows("select order_id, loaded_at from fct_orders where order_id = 'O4'") == untouched
    backfilled = fact(db)
    assert backfilled == DAY_ONE_FACT + DAY_TWO_FACT + Counter([(D1, "O11", "T1", "A2", "smb", 1100)])
    run(db.conn, "delete from fct_orders")
    load(db, D2)
    load(db, D1)
    assert fact(db) == backfilled


def test_one_account_id_in_two_tenants_keeps_one_row_per_order(db):
    load(seeded(db, [AT_MIDNIGHT, SAME_ACCOUNT_OTHER_TENANT]), D1)
    rows = fact(db)
    assert rows == Counter([(D1, "O1", "T1", "A1", "retail", 1000), (D1, "O5", "T2", "A1", "wholesale", 5000)])
    assert sum(rows.values()) == len({row[1] for row in rows})


def test_an_order_for_an_unknown_account_is_left_out(db):
    load(seeded(db, [AT_MIDNIGHT, UNKNOWN_ACCOUNT]), D1)
    assert fact(db) == Counter([(D1, "O1", "T1", "A1", "retail", 1000)])


def test_an_account_without_a_segment_lands_in_the_unknown_bucket_with_a_wide_amount(db):
    load(seeded(db, [WIDE_AMOUNT]), D1)
    assert fact(db) == Counter([(D1, "O7", "T2", "A3", "unknown", 3_000_000_000)])


def test_a_failed_insert_keeps_the_day_already_published(db):
    seeded(db, DAY_ONE)
    load(db, D1)
    db.insert("stg_order_events", [LATE_ARRIVAL])
    with pytest.raises(TimeoutError):
        load(db, D1, FailingInsert(db.conn))
    assert fact(db) == DAY_ONE_FACT


def test_two_runs_of_one_day_at_once_leave_the_rows_of_one_run(db):
    seeded(db, DAY_ONE)
    other = db.connect(timeout=0.1) if db.name == "sqlite" else db.connect()
    watcher = None if db.name == "sqlite" else db.connect()
    outcome = []

    def second_run():
        try:
            load(db, D1, other)
            outcome.append("committed")
        except Exception as exc:
            outcome.append(type(exc).__name__)

    second = threading.Thread(target=second_run)
    waiting = (lambda: False) if watcher is None else (lambda: db.lock_waits(watcher) > 0)
    load(db, D1, CommitWhenSecondRunWaits(db.conn, second, waiting))
    second.join(30)
    assert outcome, "second run still blocked"
    assert fact(db) == DAY_ONE_FACT, outcome


def test_the_table_refuses_a_second_row_for_one_order_and_day(db):
    row = (D1, "O1", "T1", "A1", "retail", 1000, datetime(2026, 11, 2, 1))
    db.insert("fct_orders", [row])
    with pytest.raises(Exception, match="(?i)unique|duplicate"):
        db.insert("fct_orders", [row])
    db.conn.rollback()


def test_the_session_matches_production(db):
    if db.name == "sqlite":
        pytest.skip("not run: sqlite is the fast tier, production runs Postgres and MySQL")
    assert {sql: db.rows(sql)[0][0] for sql in PRODUCTION[db.name]} == PRODUCTION[db.name]
