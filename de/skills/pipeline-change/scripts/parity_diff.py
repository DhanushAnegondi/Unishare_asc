import argparse
import json
import re
import sqlite3
import sys

import duckdb
import pyarrow as pa

SQLITE_HEADER = b"SQLite format 3\x00"
FLOAT_TYPES = {"FLOAT", "DOUBLE", "REAL"}
EXACT_PREFIXES = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT", "UHUGEINT", "DECIMAL")
SAMPLE_KEYS = 5


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def relation_query(relation):
    if re.match(r"\s*(select|with)\b", relation, re.IGNORECASE):
        return relation
    return f"select * from {quoted(relation)}"


def is_sqlite(path):
    with open(path, "rb") as handle:
        return handle.read(16) == SQLITE_HEADER


def fetch_arrow(spec):
    path, separator, relation = spec.partition("::")
    if not separator:
        raise SystemExit(f"source must be <database file>::<table or select>, got {spec!r}")
    query = relation_query(relation)
    if is_sqlite(path):
        source = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            cursor = source.execute(query)
            columns = [d[0] for d in cursor.description]
            rows = cursor.fetchall()
        finally:
            source.close()
        if not rows:
            return pa.table({c: pa.nulls(0) for c in columns})
        return pa.Table.from_pylist([dict(zip(columns, row)) for row in rows])
    source = duckdb.connect(path, read_only=True)
    try:
        return source.execute(query).to_arrow_table()
    finally:
        source.close()


def column_types(con, table):
    return {name: kind for name, kind, *_ in con.execute(f"describe {table}").fetchall()}


def family(kind):
    if kind.upper() in FLOAT_TYPES:
        return "float"
    if kind.upper().startswith(EXACT_PREFIXES):
        return "exact"
    return "other"


def stage(con, name, arrow, ignore, casts, where):
    con.register(f"{name}_arrow", arrow)
    present = column_types(con, f"{name}_arrow")
    dropped = [c for c in ignore if c in present]
    exclude = f" exclude ({', '.join(quoted(c) for c in dropped)})" if dropped else ""
    applied = {c: t for c, t in casts.items() if c in present}
    replace = f" replace ({', '.join(f'cast({quoted(c)} as {t}) as {quoted(c)}' for c, t in applied.items())})" if applied else ""
    con.execute(f"create table {name} as select *{exclude}{replace} from {name}_arrow where {where or 'true'}")
    return column_types(con, name)


def count(con, sql):
    return con.execute(sql).fetchone()[0]


def diff(left, right, keys, ignore=(), tolerance=None, casts=None, where=None):
    tolerance = tolerance or {}
    casts = casts or {}
    con = duckdb.connect()
    left_types = stage(con, "l", fetch_arrow(left), ignore, casts, where)
    right_types = stage(con, "r", fetch_arrow(right), ignore, casts, where)
    shared = [c for c in left_types if c in right_types]
    missing_keys = [k for k in keys if k not in shared]
    if missing_keys:
        raise SystemExit(f"key columns missing on one side: {missing_keys}")
    sizes = {"left": count(con, "select count(*) from l"), "right": count(con, "select count(*) from r")}
    lossy = {c: [left_types[c], right_types[c]] for c in shared
             if all(sizes.values()) and {family(left_types[c]), family(right_types[c])} == {"float", "exact"}}
    column_list = ", ".join(quoted(c) for c in shared)
    key_list = ", ".join(quoted(k) for k in keys)
    key_match = " and ".join(f"l.{quoted(k)} is not distinct from r.{quoted(k)}" for k in keys)
    report = {
        "rows": sizes,
        "except_all": {
            "left_minus_right": count(con, f"select count(*) from (select {column_list} from l except all select {column_list} from r)"),
            "right_minus_left": count(con, f"select count(*) from (select {column_list} from r except all select {column_list} from l)"),
        },
        "keys": {
            "only_left": count(con, f"select count(*) from l where not exists (select 1 from r where {key_match})"),
            "only_right": count(con, f"select count(*) from r where not exists (select 1 from l where {key_match})"),
            "duplicate_left": count(con, f"select count(*) from (select {key_list} from l group by all having count(*) > 1)"),
            "duplicate_right": count(con, f"select count(*) from (select {key_list} from r group by all having count(*) > 1)"),
        },
        "columns_only_left": [c for c in left_types if c not in right_types],
        "columns_only_right": [c for c in right_types if c not in left_types],
        "lossy_comparisons": lossy,
        "ignored": list(ignore),
        "tolerance": tolerance,
        "casts": casts,
        "where": where,
        "mismatches": {},
    }
    for column in (c for c in shared if c not in keys and c not in lossy):
        a, b = f"l.{quoted(column)}", f"r.{quoted(column)}"
        differs = f"(({a} is null) <> ({b} is null) or abs({a} - {b}) > {tolerance[column]})" if column in tolerance else f"{a} is distinct from {b}"
        joined = f"from l join r on {key_match} where {differs}"
        found = count(con, f"select count(*) {joined}")
        if found:
            sample = con.execute(f"select {', '.join(f'l.{quoted(k)}' for k in keys)} {joined} order by all limit {SAMPLE_KEYS}").fetchall()
            report["mismatches"][column] = {"rows": found, "sample_keys": [[str(v) for v in row] for row in sample]}
    report["zero"] = not (
        any(report["keys"].values()) or report["columns_only_left"] or report["columns_only_right"]
        or lossy or report["mismatches"]
    )
    return report


def pairs(values, convert=str):
    out = {}
    for item in values:
        name, separator, value = item.partition("=")
        if not separator:
            raise SystemExit(f"expected column=value, got {item!r}")
        out[name] = convert(value)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Key-level symmetric diff of two relations in SQLite or DuckDB files. Exit 0 only when no key, column or value differs; except_all is reported, and a --tolerance bound can pass the rows it counts.")
    parser.add_argument("left", help="<database file>::<table or select>")
    parser.add_argument("right", help="<database file>::<table or select>")
    parser.add_argument("--key", required=True, help="comma-separated key columns")
    parser.add_argument("--ignore", action="append", default=[], help="column left out of the comparison, repeatable")
    parser.add_argument("--tolerance", action="append", default=[], help="column=absolute bound, written before the run")
    parser.add_argument("--cast", action="append", default=[], help="column=TYPE applied to both sides before comparing")
    parser.add_argument("--where", help="predicate applied to both sides")
    args = parser.parse_args(argv)
    report = diff(args.left, args.right, args.key.split(","), args.ignore, pairs(args.tolerance, float), pairs(args.cast), args.where)
    print(json.dumps(report, indent=2))
    return 0 if report["zero"] else 1


if __name__ == "__main__":
    sys.exit(main())
