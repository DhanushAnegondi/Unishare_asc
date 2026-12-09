import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import erasure_proof

SUBJECT = 4417
REQUESTED_ON = date(2026, 11, 29)
RAW_DAYS = (date(2026, 11, 20), date(2026, 11, 21), date(2026, 11, 22))
SNAPSHOT_DAY = date(2026, 11, 25)
LOG_DAY = date(2026, 11, 27)
FIRST = ("asha", "bruno", "chen", "dara", "elif", "farid", "greta", "hiro")
LAST = ("rao", "silva", "wu", "okafor", "novak")
ARMS = ("delete", "ledger-in-place", "ledger")
CURATED_SCHEMA = """
create table if not exists customers (customer_id integer primary key, name text, email text, country text);
create table if not exists orders (order_id integer primary key, customer_id integer, amount_cents integer, order_date text);
"""
REJECTS_SCHEMA = "create table if not exists rejects (customer_id integer, reason text, payload text, received_on text);"


@dataclass(frozen=True)
class Policy:
    deadline_days: int = 30
    raw_retention_days: int = 21
    snapshot_retention_days: int = 28
    log_retention_days: int = 14

    def deadline(self):
        return REQUESTED_ON + timedelta(days=self.deadline_days)


@dataclass(frozen=True)
class Result:
    before: list
    after: list
    others_before: tuple
    others_after: tuple


def customers():
    return [
        {
            "type": "customer",
            "customer_id": 4400 + i,
            "name": f"{FIRST[i % 8].title()} {LAST[i // 8].title()}",
            "email": f"{FIRST[i % 8]}.{LAST[i // 8]}@example.com",
            "country": ("IN", "BR", "DE", "JP")[i % 4],
            "received_on": RAW_DAYS[0].isoformat(),
        }
        for i in range(40)
    ]


def orders():
    rows = []
    for customer in customers():
        for k in range(3):
            n = len(rows)
            invalid = k == 2 and customer["customer_id"] in (SUBJECT, 4431)
            rows.append(
                {
                    "type": "order",
                    "order_id": 9000000 + n,
                    "customer_id": customer["customer_id"],
                    "email": customer["email"],
                    "amount_cents": None if invalid else 1000 + n * 37 % 5000,
                    "order_date": RAW_DAYS[k].isoformat(),
                    "received_on": RAW_DAYS[k].isoformat(),
                }
            )
    return rows


def write_raw(root):
    raw = root / "raw"
    raw.mkdir()
    by_day = {day.isoformat(): [] for day in RAW_DAYS}
    for record in customers() + orders():
        by_day[record["received_on"]].append(json.dumps(record) + "\n")
    for day, lines in by_day.items():
        (raw / f"{day}.jsonl").write_text("".join(lines), encoding="utf-8")


def read_raw(root):
    return [json.loads(line) for path in sorted((root / "raw").glob("*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]


def ledger_ids(root):
    path = root / "erasure.db"
    if not path.exists():
        return set()
    with closing(sqlite3.connect(path)) as db:
        return {row[0] for row in db.execute("select customer_id from erasure_ledger")}


def invalid(record):
    return record["type"] == "order" and (record["amount_cents"] is None or record["amount_cents"] <= 0)


def write_db(path, schema, tables):
    target = path.with_name(path.name + ".next")
    target.unlink(missing_ok=True)
    with closing(sqlite3.connect(target)) as db:
        db.executescript(schema)
        for table, rows in tables.items():
            if rows:
                marks = ", ".join("?" * len(rows[0]))
                db.executemany(f"insert into {table} values ({marks})", rows)
        db.commit()
    os.replace(target, path)


def rebuild(root):
    erased = ledger_ids(root)
    records = read_raw(root)
    kept = [r for r in records if r["customer_id"] not in erased]
    write_db(
        root / "curated.db",
        CURATED_SCHEMA,
        {
            "customers": [(r["customer_id"], r["name"], r["email"], r["country"]) for r in kept if r["type"] == "customer"],
            "orders": [
                (r["order_id"], r["customer_id"], r["amount_cents"], r["order_date"])
                for r in kept
                if r["type"] == "order" and not invalid(r)
            ],
        },
    )
    write_db(
        root / "rejects.db",
        REJECTS_SCHEMA,
        {"rejects": [(r["customer_id"], "amount missing or not positive", json.dumps(r), r["received_on"]) for r in kept if invalid(r)]},
    )


def write_logs(root):
    logs = root / "logs"
    logs.mkdir()
    people = {c["customer_id"]: c["email"] for c in customers()}
    lines = [
        f"{LOG_DAY}T08:14:02Z INFO password reset sent to {people[SUBJECT]}",
        f"{LOG_DAY}T08:20:41Z INFO password reset sent to {people[4402]}",
        f"{LOG_DAY}T09:01:44Z WARN bounce from {people[SUBJECT]}",
        f"{LOG_DAY}T09:30:00Z INFO nightly rebuild done",
    ]
    (logs / f"app-{LOG_DAY}.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def seed(root):
    root.mkdir(parents=True)
    write_raw(root)
    rebuild(root)
    shutil.copyfile(root / "curated.db", root / "dev_clone.db")
    (root / "snapshots").mkdir()
    shutil.copyfile(root / "curated.db", root / "snapshots" / f"{SNAPSHOT_DAY}.db")
    write_logs(root)


def identifiers(root, subject):
    with closing(sqlite3.connect(root / "curated.db")) as db:
        return db.execute("select name, email from customers where customer_id = ?", (subject,)).fetchone()


def record(root, subject):
    with closing(sqlite3.connect(root / "erasure.db")) as db:
        db.execute("create table if not exists erasure_ledger (customer_id integer primary key, erased_on text not null)")
        db.execute("insert or ignore into erasure_ledger values (?, ?)", (subject, REQUESTED_ON.isoformat()))
        db.commit()


def delete_in_place(root, subject):
    for name, tables in (("curated.db", ("customers", "orders")), ("rejects.db", ("rejects",))):
        with closing(sqlite3.connect(root / name)) as db:
            for table in tables:
                db.execute(f"delete from {table} where customer_id = ?", (subject,))
            db.commit()


def erase(root, subject, arm):
    if arm != "delete":
        record(root, subject)
    if arm == "ledger":
        rebuild(root)
    else:
        delete_in_place(root, subject)
    shutil.copyfile(root / "curated.db", root / "dev_clone.db")
    rebuild(root)


def store_table(policy):
    both = {"customers": "customer_id", "orders": "customer_id"}
    return {
        "erasure_deadline_days": policy.deadline_days,
        "stores": [
            {"name": "curated", "db": "curated.db", "tables": both},
            {"name": "rejects", "db": "rejects.db", "tables": {"rejects": "customer_id"}},
            {"name": "dev_clone", "db": "dev_clone.db", "tables": both},
            {"name": "snapshot", "files": "snapshots/*.db", "tables": both, "retention_days": policy.snapshot_retention_days, "erased_in_place": False},
            {"name": "raw", "files": "raw/*.jsonl", "retention_days": policy.raw_retention_days, "erased_in_place": False, "needs_ledger": True},
            {"name": "logs", "files": "logs/*.log", "retention_days": policy.log_retention_days, "erased_in_place": False},
        ],
        "ledger": {"db": "erasure.db", "table": "erasure_ledger", "column": "customer_id"},
    }


def prove(root, subject, idents, policy):
    return erasure_proof.prove(root, store_table(policy), subject, idents, REQUESTED_ON)

def others(root, subject):
    with closing(sqlite3.connect(root / "curated.db")) as db:
        people = db.execute("select count(*) from customers where customer_id <> ?", (subject,)).fetchone()[0]
        sold = db.execute("select count(*) from orders where customer_id <> ?", (subject,)).fetchone()[0]
    with closing(sqlite3.connect(root / "rejects.db")) as db:
        rejected = db.execute("select count(*) from rejects where customer_id <> ?", (subject,)).fetchone()[0]
    return people, sold, rejected


def drill(root, arm, policy):
    seed(root)
    idents = identifiers(root, SUBJECT)
    before, others_before = prove(root, SUBJECT, idents, policy), others(root, SUBJECT)
    erase(root, SUBJECT, arm)
    return Result(before, prove(root, SUBJECT, idents, policy), others_before, others(root, SUBJECT))


def print_proofs(title, proofs):
    print(title)
    print(f"  {'store':<21}{'rows':>5}{'file_hits':>11}  {'held_until':<12}verdict")
    for p in proofs:
        print(f"  {p.store:<21}{p.rows:>5}{p.file_hits:>11}  {str(p.held_until or '-'):<12}{p.verdict}")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", choices=ARMS, default="ledger")
    parser.add_argument("--snapshot-retention-days", type=int, default=Policy.snapshot_retention_days)
    parser.add_argument("--workdir", type=Path)
    args = parser.parse_args(argv)
    policy = Policy(snapshot_retention_days=args.snapshot_retention_days)
    root = args.workdir or Path(tempfile.mkdtemp(prefix="erasure-drill-")) / "work"
    result = drill(root, args.arm, policy)
    print(f"arm {args.arm}, subject {SUBJECT}, requested {REQUESTED_ON}, deadline {policy.deadline()}, workdir {root}")
    print_proofs("before erasure", result.before)
    print_proofs("after erasure and the next rebuild", result.after)
    print(f"other customers (customers, orders, rejects): before {result.others_before}, after {result.others_after}")
    return 0 if all(p.ok for p in result.after) and result.others_before == result.others_after else 1


if __name__ == "__main__":
    sys.exit(main())
