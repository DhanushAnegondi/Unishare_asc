from __future__ import annotations

import hashlib
import math
import sqlite3
import sys
import time
from collections.abc import Callable
from datetime import datetime, timedelta

DATASET = "fct_partner_orders"
BAD_DAY = "2026-11-26"
SINK_SEVERITY = {"regulatory": 1, "partner_file": 1, "reverse_etl": 1, "dashboard": 2, "table": 3}

SCHEMA = """
CREATE TABLE pipeline_runs (
    run_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, interval_start TEXT NOT NULL, interval_end TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed')), rows_out INTEGER,
    incident_id TEXT, code_version TEXT NOT NULL);
CREATE TABLE calendar (day TEXT PRIMARY KEY, holiday TEXT NOT NULL);
CREATE TABLE file_manifest (partition_date TEXT, file_name TEXT, rows_expected INTEGER, key_checksum TEXT,
    PRIMARY KEY (partition_date, file_name));
CREATE TABLE file_ledger (partition_date TEXT, file_name TEXT, rows_loaded INTEGER, key_checksum TEXT,
    PRIMARY KEY (partition_date, file_name));
CREATE TABLE landing (partition_date TEXT, file_name TEXT, order_id INTEGER);
CREATE TABLE fct_partner_orders (partition_date TEXT, order_id INTEGER, run_id TEXT);
CREATE TABLE dataset_status (dataset TEXT PRIMARY KEY, last_complete_date TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('fail_closed', 'fail_open')));
CREATE VIEW v_fct_partner_orders AS
    SELECT f.* FROM fct_partner_orders AS f JOIN dataset_status AS s ON s.dataset = 'fct_partner_orders'
    WHERE s.mode = 'fail_open' OR f.partition_date <= s.last_complete_date;
CREATE VIEW v_manifest_gaps AS
    SELECT m.partition_date, m.file_name,
           CASE WHEN l.file_name IS NULL THEN 'missing' WHEN l.rows_loaded <> m.rows_expected THEN 'short'
                ELSE 'different keys' END AS problem
    FROM file_manifest AS m LEFT JOIN file_ledger AS l USING (partition_date, file_name)
    WHERE l.file_name IS NULL OR l.rows_loaded <> m.rows_expected OR l.key_checksum <> m.key_checksum
    UNION ALL
    SELECT l.partition_date, l.file_name, 'not in manifest' FROM file_ledger AS l
    WHERE NOT EXISTS (SELECT 1 FROM file_manifest AS m
                      WHERE m.partition_date = l.partition_date AND m.file_name = l.file_name);
CREATE TABLE reads (reader TEXT, sink TEXT NOT NULL CHECK (sink IN ('table', 'dashboard', 'reverse_etl',
    'partner_file', 'regulatory')), dataset TEXT, partition_date TEXT, read_at TEXT);
CREATE TABLE backfill_ledger (
    backfill_id TEXT, dataset TEXT, chunk_start TEXT, chunk_end TEXT,
    status TEXT NOT NULL CHECK (status IN ('planned', 'running', 'written', 'verified', 'failed')),
    code_version TEXT NOT NULL, owner TEXT, lease_until TEXT, evidence_table TEXT,
    rows_expected INTEGER, rows_written INTEGER, attempt INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (backfill_id, chunk_start));
"""

COMPLETENESS = """
SELECT r.rows_out, avg(b.rows_out), count(b.rows_out), (SELECT holiday FROM calendar WHERE day = r.interval_start)
FROM pipeline_runs AS r
LEFT JOIN pipeline_runs AS b
  ON b.dataset = r.dataset AND b.status = 'success' AND b.incident_id IS NULL
 AND julianday(r.interval_start) - julianday(b.interval_start) IN (7, 14, 21, 28)
 AND b.interval_start NOT IN (SELECT day FROM calendar)
WHERE r.dataset = :dataset AND r.interval_start = :day AND r.status = 'success'
GROUP BY r.run_id
"""

CLAIM = """
UPDATE backfill_ledger
SET status = 'running', attempt = attempt + 1, owner = :owner, lease_until = :lease_until
WHERE backfill_id = :bf AND chunk_start = :day AND code_version = :deployed AND evidence_table IS NOT NULL
  AND (status IN ('planned', 'failed') OR (status = 'running' AND lease_until < :now))
  AND NOT EXISTS (SELECT 1 FROM v_manifest_gaps WHERE partition_date = :day)
"""

FRESHNESS = """
WITH RECURSIVE chain(day) AS (
    SELECT :since
    UNION ALL
    SELECT date(c.day, '+1 day') FROM chain AS c
    WHERE EXISTS (SELECT 1 FROM pipeline_runs WHERE dataset = :dataset AND status = 'success'
                  AND interval_start = c.day AND interval_end = date(c.day, '+1 day'))
)
SELECT max(day) FROM chain
"""


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.executescript(SCHEMA)
    return db


def key_checksum(order_ids: list[int]) -> str:
    return hashlib.sha256(",".join(map(str, sorted(order_ids))).encode()).hexdigest()[:16]


def land_file(db: sqlite3.Connection, day: str, name: str, order_ids: list[int]) -> None:
    db.execute("DELETE FROM landing WHERE partition_date = ? AND file_name = ?", (day, name))
    db.executemany("INSERT INTO landing VALUES (?, ?, ?)", [(day, name, i) for i in order_ids])
    db.execute("INSERT OR REPLACE INTO file_ledger VALUES (?, ?, ?, ?)", (day, name, len(order_ids), key_checksum(order_ids)))


def load_partition(db: sqlite3.Connection, day: str, run_id: str) -> int:
    db.execute("DELETE FROM fct_partner_orders WHERE partition_date = ?", (day,))
    return db.execute("INSERT INTO fct_partner_orders SELECT partition_date, order_id, ? FROM landing "
                      "WHERE partition_date = ?", (run_id, day)).rowcount


def completeness(db: sqlite3.Connection, day: str) -> tuple[int, float | None, int, str | None]:
    return db.execute(COMPLETENESS, {"dataset": DATASET, "day": day}).fetchone()


def manifest_gaps(db: sqlite3.Connection, day: str) -> list[tuple[str, str]]:
    return db.execute("SELECT file_name, problem FROM v_manifest_gaps WHERE partition_date = ? ORDER BY 1, 2",
                      (day,)).fetchall()


def blast_radius(db: sqlite3.Connection, day: str) -> tuple[int, list[tuple[str, str]]]:
    readers = db.execute("SELECT reader, sink FROM reads WHERE dataset = ? AND partition_date = ? ORDER BY read_at",
                         (DATASET, day)).fetchall()
    return min((SINK_SEVERITY[sink] for _, sink in readers), default=3), readers


def pin(db: sqlite3.Connection, last_complete: str) -> None:
    db.execute("UPDATE dataset_status SET last_complete_date = ? WHERE dataset = ?", (last_complete, DATASET))


def keep_evidence(db: sqlite3.Connection, bf: str, day: str) -> str:
    table = "evidence_" + hashlib.sha256(f"{bf}/{day}".encode()).hexdigest()[:8]
    db.execute(f"CREATE TABLE {table} AS SELECT * FROM fct_partner_orders WHERE partition_date = ?", (day,))
    db.execute("UPDATE backfill_ledger SET evidence_table = ? WHERE backfill_id = ? AND chunk_start = ?", (table, bf, day))
    return table


def plan_chunk(db: sqlite3.Connection, bf: str, day: str, version: str, rows_expected: int) -> None:
    end = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
    db.execute("INSERT INTO backfill_ledger (backfill_id, dataset, chunk_start, chunk_end, status, code_version, "
               "rows_expected) VALUES (?, ?, ?, ?, 'planned', ?, ?)", (bf, DATASET, day, end, version, rows_expected))


def claim(db: sqlite3.Connection, bf: str, day: str, owner: str, now: datetime, deployed: str,
          lease: timedelta = timedelta(minutes=30)) -> str:
    changed = db.execute(CLAIM, {"bf": bf, "day": day, "owner": owner, "deployed": deployed,
                                 "now": now.isoformat(), "lease_until": (now + lease).isoformat()}).rowcount
    if changed == 1:
        return "claimed"
    if db.execute("SELECT evidence_table FROM backfill_ledger WHERE backfill_id = ? AND chunk_start = ?",
                  (bf, day)).fetchone()[0] is None:
        return "refused: no evidence copy"
    if manifest_gaps(db, day):
        return "refused: manifest gaps"
    return "refused: held, finished or another code version"


def ledger_row(db: sqlite3.Connection, bf: str, day: str) -> tuple[str, int, str | None]:
    return db.execute("SELECT status, attempt, owner FROM backfill_ledger WHERE backfill_id = ? AND chunk_start = ?",
                      (bf, day)).fetchone()


def write_chunk(db: sqlite3.Connection, bf: str, day: str, owner: str, attempt: int) -> int | None:
    db.execute("BEGIN IMMEDIATE")
    held = db.execute("UPDATE backfill_ledger SET status = 'written' WHERE backfill_id = ? AND chunk_start = ? "
                      "AND owner = ? AND attempt = ? AND status = 'running'", (bf, day, owner, attempt)).rowcount
    if held != 1:
        db.execute("ROLLBACK")
        return None
    written = load_partition(db, day, f"{bf}/{day}/{attempt}")
    db.execute("UPDATE backfill_ledger SET rows_written = ? WHERE backfill_id = ? AND chunk_start = ?", (written, bf, day))
    db.execute("COMMIT")
    return written


def verify_chunk(db: sqlite3.Connection, bf: str, day: str) -> bool:
    (rows_expected,) = db.execute("SELECT rows_expected FROM backfill_ledger WHERE backfill_id = ? AND chunk_start = ?",
                                  (bf, day)).fetchone()
    rows, keys = db.execute("SELECT count(*), count(DISTINCT order_id) FROM fct_partner_orders WHERE partition_date = ?",
                            (day,)).fetchone()
    ok = rows == keys == rows_expected
    db.execute("UPDATE backfill_ledger SET status = ? WHERE backfill_id = ? AND chunk_start = ?",
               ("verified" if ok else "failed", bf, day))
    return ok


def freshness_alarm(open_db: Callable[[], sqlite3.Connection], since: str, expected_end: str) -> str | None:
    try:
        (latest,) = open_db().execute(FRESHNESS, {"dataset": DATASET, "since": since}).fetchone()
    except Exception as error:
        return f"checker cannot read the run table: {error}"
    if latest < expected_end:
        return f"{DATASET} complete only to {latest}, expected {expected_end}"
    return None


def p95(values: list[float]) -> float:
    ranked = sorted(values)
    return ranked[math.ceil(0.95 * len(ranked)) - 1]


def predicted_breach(minutes_to_deadline: float, remaining_runtimes_min: list[float], response_min: float) -> bool:
    return minutes_to_deadline < p95(remaining_runtimes_min) + response_min


def retry_ticket(retried: int, attempts: int, baseline_retried: int, baseline_attempts: int) -> bool:
    return retried * baseline_attempts > baseline_retried * attempts


def seed(db: sqlite3.Connection) -> None:
    db.executemany("INSERT INTO calendar VALUES (?, ?)", [("2026-10-29", "partner shutdown"), ("2026-11-26", "Thanksgiving")])
    history = [("2026-10-29", 1480, None), ("2026-11-05", 2975, None), ("2026-11-12", 1210, "INC-311"),
               ("2026-11-19", 3025, None)]
    for day, rows, incident in history:
        end = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
        db.execute("INSERT INTO pipeline_runs VALUES (?, ?, ?, ?, 'success', ?, ?, 'v41')",
                   (f"live-{day}", DATASET, day, end, rows, incident))
    db.executemany("INSERT INTO file_manifest VALUES (?, ?, 1000, ?)",
                   [(BAD_DAY, f"part-{n}.csv", key_checksum(list(range(n * 1000, n * 1000 + 1000)))) for n in range(3)])
    db.execute("INSERT INTO dataset_status VALUES (?, ?, 'fail_closed')", (DATASET, BAD_DAY))


def ready_chunk(db: sqlite3.Connection, bf: str) -> None:
    seed(db)
    for n in range(3):
        land_file(db, BAD_DAY, f"part-{n}.csv", list(range(n * 1000, n * 1000 + 1000)))
    plan_chunk(db, bf, BAD_DAY, "v42", 3000)
    assert claim(db, bf, BAD_DAY, "worker-a", datetime(2026, 11, 27, 6, 40), "v42") == "refused: no evidence copy"
    keep_evidence(db, bf, BAD_DAY)


def incident() -> str:
    db = connect()
    seed(db)
    land_file(db, BAD_DAY, "part-0.csv", list(range(0, 1000)))
    land_file(db, BAD_DAY, "part-1.csv", list(range(1000, 2000)))
    rows = load_partition(db, BAD_DAY, f"live-{BAD_DAY}")
    db.execute("INSERT INTO pipeline_runs VALUES (?, ?, ?, '2026-11-27', 'success', ?, NULL, 'v41')",
               (f"live-{BAD_DAY}", DATASET, BAD_DAY, rows))
    db.executemany("INSERT INTO reads VALUES (?, ?, ?, ?, ?)", [
        ("fulfilment-board", "dashboard", DATASET, BAD_DAY, "2026-11-27T06:20:00"),
        ("crm-sync", "reverse_etl", DATASET, BAD_DAY, "2026-11-27T06:30:00")])

    loaded, baseline, samples, holiday = completeness(db, BAD_DAY)
    assert (loaded, baseline, samples, holiday) == (2000, 3000.0, 2, "Thanksgiving"), (loaded, baseline, samples, holiday)
    assert manifest_gaps(db, BAD_DAY) == [("part-2.csv", "missing")]
    severity, readers = blast_radius(db, BAD_DAY)
    assert (severity, [r for r, _ in readers]) == (1, ["fulfilment-board", "crm-sync"]), (severity, readers)
    started = time.perf_counter()
    pin(db, "2026-11-25")
    pinned_ms = (time.perf_counter() - started) * 1000
    assert db.execute("SELECT count(*) FROM v_fct_partner_orders").fetchone() == (0,)

    bf, t0 = "BF-2026-11-27-partner", datetime(2026, 11, 27, 6, 45)
    plan_chunk(db, bf, BAD_DAY, "v42", 3000)
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "refused: no evidence copy"
    evidence = keep_evidence(db, bf, BAD_DAY)
    assert db.execute(f"SELECT count(*) FROM {evidence}").fetchone() == (2000,)
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "refused: manifest gaps"
    land_file(db, BAD_DAY, "part-2.csv", list(range(1000, 2000)))
    assert manifest_gaps(db, BAD_DAY) == [("part-2.csv", "different keys")]
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "refused: manifest gaps"
    land_file(db, BAD_DAY, "part-3.csv", list(range(3000, 3010)))
    land_file(db, BAD_DAY, "part-2.csv", list(range(2000, 3000)))
    assert manifest_gaps(db, BAD_DAY) == [("part-3.csv", "not in manifest")]
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "refused: manifest gaps"
    db.execute("DELETE FROM landing WHERE file_name = 'part-3.csv'")
    db.execute("DELETE FROM file_ledger WHERE file_name = 'part-3.csv'")
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v41") == "refused: held, finished or another code version"
    assert ledger_row(db, bf, BAD_DAY) == ("planned", 0, None)
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "claimed"
    assert write_chunk(db, bf, BAD_DAY, "worker-a", 1) == 3000
    assert verify_chunk(db, bf, BAD_DAY)
    assert ledger_row(db, bf, BAD_DAY) == ("verified", 1, "worker-a")
    assert claim(db, bf, BAD_DAY, "worker-b", t0 + timedelta(hours=2), "v42").startswith("refused: held")
    pin(db, BAD_DAY)
    assert db.execute("SELECT count(*), count(DISTINCT order_id) FROM v_fct_partner_orders").fetchone() == (3000, 3000)
    return (f"incident: loaded {loaded} of baseline {baseline:.0f} ({samples} clean weeks, {holiday}), severity {severity} "
            f"from {readers[-1][0]}, pinned in {pinned_ms:.2f} ms, evidence {evidence} 2000 rows, "
            f"verified on attempt 1 by worker-a")


def lease_takeover() -> str:
    db, bf, t0 = connect(), "BF-lease", datetime(2026, 11, 27, 6, 45)
    ready_chunk(db, bf)
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "claimed"
    assert claim(db, bf, BAD_DAY, "worker-b", t0 + timedelta(minutes=10), "v42").startswith("refused: held")
    assert claim(db, bf, BAD_DAY, "worker-b", t0 + timedelta(minutes=31), "v42") == "claimed"
    assert write_chunk(db, bf, BAD_DAY, "worker-a", 1) is None
    assert db.execute("SELECT count(*) FROM fct_partner_orders").fetchone() == (0,)
    assert write_chunk(db, bf, BAD_DAY, "worker-b", 2) == 3000
    assert verify_chunk(db, bf, BAD_DAY)
    assert ledger_row(db, bf, BAD_DAY) == ("verified", 2, "worker-b")
    return "lease: worker-a's write after its lease expired was refused, worker-b verified on attempt 2"


def resend_after_claim() -> str:
    db, bf, t0 = connect(), "BF-resend", datetime(2026, 11, 27, 6, 45)
    ready_chunk(db, bf)
    assert claim(db, bf, BAD_DAY, "worker-a", t0, "v42") == "claimed"
    land_file(db, BAD_DAY, "part-2.csv", list(range(1000, 2000)))
    db.execute("UPDATE file_manifest SET key_checksum = ? WHERE file_name = 'part-2.csv'",
               (key_checksum(list(range(1000, 2000))),))
    assert manifest_gaps(db, BAD_DAY) == []
    assert write_chunk(db, bf, BAD_DAY, "worker-a", 1) == 3000
    assert not verify_chunk(db, bf, BAD_DAY)
    assert db.execute("SELECT count(DISTINCT order_id) FROM fct_partner_orders").fetchone() == (2000,)
    assert ledger_row(db, bf, BAD_DAY) == ("failed", 1, "worker-a")
    return "re-send: part-2 re-sent with part-1's keys and a matching manifest wrote 3000 rows, 2000 keys; verify failed"


def freshness() -> str:
    db = connect()
    seed(db)
    db.execute("INSERT INTO pipeline_runs VALUES ('live-2026-11-26', ?, '2026-11-26', '2026-11-27', 'success', 3000, NULL, 'v42')",
               (DATASET,))
    assert freshness_alarm(lambda: db, "2026-11-26", "2026-11-27") is None
    db.execute("INSERT INTO pipeline_runs VALUES ('bf-2026-10-01', ?, '2026-10-01', '2026-10-02', 'success', 10, NULL, 'v42')",
               (DATASET,))
    db.execute("INSERT INTO pipeline_runs VALUES ('live-2026-11-27', ?, '2026-11-27', '2026-11-28', 'failed', 0, NULL, 'v42')",
               (DATASET,))
    late = freshness_alarm(lambda: db, "2026-11-26", "2026-11-28")
    assert late == f"{DATASET} complete only to 2026-11-27, expected 2026-11-28", late
    db.execute("INSERT INTO pipeline_runs VALUES ('live-2026-11-28', ?, '2026-11-28', '2026-11-29', 'success', 3000, NULL, 'v42')",
               (DATASET,))
    hole = freshness_alarm(lambda: db, "2026-11-26", "2026-11-29")
    assert hole == f"{DATASET} complete only to 2026-11-27, expected 2026-11-29", hole
    blind = freshness_alarm(lambda: sqlite3.connect("file:absent?mode=ro", uri=True), "2026-11-26", "2026-11-28")
    assert blind.startswith("checker cannot read"), blind
    return f"freshness: {late}; a success on the 28th leaves the failed 27th a hole: {hole}; unreadable run table: {blind}"


def signals() -> str:
    history = [40, 42, 44, 45, 47, 48, 50, 52, 55, 58, 60, 61, 63, 65, 70, 72, 75, 80, 95, 130]
    assert p95(history) == 95
    assert not predicted_breach(125, history, 30) and predicted_breach(124, history, 30)
    assert retry_ticket(28, 280, 10, 200) and not retry_ticket(14, 280, 10, 200)
    return ("signals: p95 remaining 95 min + 30 response pages below 125 min to deadline; 28 retries in 280 attempts "
            "against a baseline of 10 in 200 is a ticket, 14 is not")


def main() -> int:
    for scenario in (incident, lease_takeover, resend_after_claim, freshness, signals):
        print(scenario())
    return 0


if __name__ == "__main__":
    sys.exit(main())
