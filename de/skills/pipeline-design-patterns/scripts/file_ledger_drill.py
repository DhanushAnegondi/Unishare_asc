import hashlib
import sqlite3
import sys

SCHEMA = """
CREATE TABLE file_ledger (file_key TEXT PRIMARY KEY);
CREATE TABLE landed (path TEXT NOT NULL, row_no INTEGER NOT NULL, line TEXT NOT NULL, PRIMARY KEY (path, row_no));
CREATE TABLE published (set_id TEXT PRIMARY KEY);
"""


class DrillFailed(AssertionError):
    pass


def expect(condition, message):
    if not condition:
        raise DrillFailed(message)


def connect():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    return db


def file_key(path, data):
    return f"{path}|{len(data)}|{hashlib.sha256(data).hexdigest()}"


def load_files(db, files):
    for path, data in files.items():
        key = file_key(path, data)
        if db.execute("SELECT 1 FROM file_ledger WHERE file_key = ?", (key,)).fetchone():
            continue
        with db:
            db.execute("DELETE FROM landed WHERE path = ?", (path,))
            db.executemany("INSERT INTO landed VALUES (?, ?, ?)",
                           [(path, n, line) for n, line in enumerate(data.decode().splitlines())])
            db.execute("INSERT INTO file_ledger VALUES (?)", (key,))


def publish(db, set_id, manifest):
    present = {path for (path,) in db.execute("SELECT DISTINCT path FROM landed")}
    if present >= set(manifest):
        with db:
            db.execute("INSERT OR IGNORE INTO published VALUES (?)", (set_id,))


def lines(db, path):
    return [line for (line,) in db.execute("SELECT line FROM landed WHERE path = ? ORDER BY row_no", (path,))]


def case_corrected_redrop_replaces_the_first_drop():
    db = connect()
    load_files(db, {"orders_2026-11-20.csv": b"1,500"})
    load_files(db, {"orders_2026-11-20.csv": b"1,550\n2,90"})
    expect(lines(db, "orders_2026-11-20.csv") == ["1,550", "2,90"], f"after the corrected re-drop: {lines(db, 'orders_2026-11-20.csv')}")


def case_same_file_dropped_twice_loads_once():
    db = connect()
    drop = {"orders_2026-11-20.csv": b"1,500\n2,90"}
    load_files(db, drop)
    load_files(db, drop)
    expect(db.execute("SELECT count(*) FROM file_ledger").fetchone() == (1,), "the same bytes were ledgered twice")
    expect(lines(db, "orders_2026-11-20.csv") == ["1,500", "2,90"], "the second drop changed the landed rows")


def case_partial_set_is_not_published():
    db = connect()
    manifest = ["part-0.csv", "part-1.csv", "part-2.csv"]
    load_files(db, {"part-0.csv": b"a", "part-1.csv": b"b"})
    publish(db, "2026-11-20", manifest)
    expect(db.execute("SELECT count(*) FROM published").fetchone() == (0,), "a set missing a manifest file was published")
    load_files(db, {"part-2.csv": b"c"})
    publish(db, "2026-11-20", manifest)
    expect(db.execute("SELECT count(*) FROM published").fetchone() == (1,), "the complete set was not published")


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
