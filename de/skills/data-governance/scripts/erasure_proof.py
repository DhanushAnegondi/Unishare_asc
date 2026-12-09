import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class Proof:
    store: str
    query: str
    rows: int
    file_hits: int
    held_until: date | None
    verdict: str

    @property
    def ok(self):
        return self.verdict != "OPEN"


def file_hits(path, needles):
    return sum(path.read_bytes().count(n) for n in needles)


def table_rows(path, tables, subject):
    with closing(sqlite3.connect(path)) as db:
        return sum(db.execute(f"select count(*) from {t} where {c} = ?", (subject,)).fetchone()[0] for t, c in tables.items())


def line_rows(path, idents):
    return sum(any(i in line for i in idents) for line in path.read_text(encoding="utf-8").splitlines())


def stamped(path):
    found = DAY.search(path.name)
    return date.fromisoformat(found.group()) if found else None


def ledger_holds(base, policy, subject):
    spec = policy.get("ledger")
    if not spec or not (base / spec["db"]).exists():
        return False
    with closing(sqlite3.connect(base / spec["db"])) as db:
        try:
            return db.execute(f"select count(*) from {spec['table']} where {spec['column']} = ?", (subject,)).fetchone()[0] > 0
        except sqlite3.OperationalError:
            return False


def verdict(store, rows, found, held, deadline, ledgered):
    if rows + found == 0:
        return "zero"
    expires = not store.get("erased_in_place", True) and held is not None and held <= deadline
    return f"expires {held}" if expires and (ledgered or not store.get("needs_ledger", False)) else "OPEN"


def unit_proof(store, name, paths, subject, idents, deadline, ledgered):
    needles = [i.encode() for i in idents]
    tables = store.get("tables")
    query = "; ".join(f"select count(*) from {t} where {c} = {subject!r}" for t, c in tables.items()) if tables else "lines holding an identifier"
    counts = [(p, table_rows(p, tables, subject) if tables else line_rows(p, idents), file_hits(p, needles)) for p in paths]
    holding = [p for p, rows, found in counts if rows + found]
    rows, found = sum(c[1] for c in counts), sum(c[2] for c in counts)
    days = [stamped(p) for p in holding]
    held = None if not holding or None in days else max(days) + timedelta(days=store.get("retention_days", 0))
    return Proof(name, query, rows, found, held, verdict(store, rows, found, held, deadline, ledgered))


def prove(base, policy, subject, idents, requested):
    base = Path(base)
    deadline = requested + timedelta(days=policy["erasure_deadline_days"])
    ledgered = ledger_holds(base, policy, subject)
    proofs = []
    for store in policy["stores"]:
        if "db" in store:
            if not (base / store["db"]).exists():
                raise FileNotFoundError(base / store["db"])
            units = [(store["name"], [base / store["db"]])]
        elif "tables" in store:
            units = [(f"{store['name']} {stamped(p) or p.stem}", [p]) for p in sorted(base.glob(store["files"]))]
        else:
            units = [(store["name"], sorted(base.glob(store["files"])))]
        proofs += [unit_proof(store, name, paths, subject, idents, deadline, ledgered) for name, paths in units]
    spec = policy.get("ledger")
    if spec:
        path = base / spec["db"]
        found = file_hits(path, [i.encode() for i in idents]) if path.exists() else 0
        recorded = int(ledgered)
        query = f"select count(*) from {spec['table']} where {spec['column']} = {subject!r}"
        proofs.append(Proof("ledger", query, recorded, found, None, "recorded" if recorded == 1 and found == 0 else "OPEN"))
    return proofs


def render(proofs):
    lines = ["| store | query | rows | identifier_bytes | held_until | verdict |", "|---|---|---|---|---|---|"]
    lines += [f"| {p.store} | {p.query} | {p.rows} | {p.file_hits} | {p.held_until or '-'} | {p.verdict} |" for p in proofs]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="One proof line per store of a store table: zero, expires <date> or OPEN. Exit 1 on any OPEN.")
    parser.add_argument("policy", type=Path, help="store table like assets/retention-policy.json, with tables for database stores and a ledger entry")
    parser.add_argument("--base", type=Path, help="directory the store paths are relative to, default the policy's directory")
    parser.add_argument("--subject", required=True, help="the subject key the stores are queried by")
    parser.add_argument("--ident", action="append", default=[], required=True, help="an identifier byte string to scan for, repeatable; never written to the output")
    parser.add_argument("--requested", type=date.fromisoformat, required=True, help="the day the erasure was requested")
    parser.add_argument("--out", type=Path, help="proof file to write, kept with the ledger")
    args = parser.parse_args(argv)
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    subject = int(args.subject) if args.subject.isdigit() else args.subject
    proofs = prove(args.base or args.policy.parent, policy, subject, args.ident, args.requested)
    text = render(proofs)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if all(p.ok for p in proofs) else 1


if __name__ == "__main__":
    sys.exit(main())
