from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPS, RESTATE = "ops_drill.py", "restate_drill.py"

MUTANTS = [
    ("claim ignores status", OPS, "\n  AND (status IN ('planned', 'failed') OR (status = 'running' AND lease_until < :now))", ""),
    ("claim ignores lease expiry", OPS, "(status = 'running' AND lease_until < :now)", "status = 'running'"),
    ("claim ignores manifest gaps", OPS, "\n  AND NOT EXISTS (SELECT 1 FROM v_manifest_gaps WHERE partition_date = :day)", ""),
    ("claim ignores evidence copy", OPS, " AND evidence_table IS NOT NULL", ""),
    ("claim ignores code version", OPS, " AND code_version = :deployed", ""),
    ("write not fenced by owner and attempt", OPS, "AND owner = ? AND attempt = ? AND status = 'running'\", (bf, day, owner, attempt)", "\", (bf, day)"),
    ("verify counts rows only", OPS, "ok = rows == keys == rows_expected", "ok = rows == rows_expected"),
    ("verify accepts any rows", OPS, "ok = rows == keys == rows_expected", "ok = rows > 0"),
    ("overwrite without delete", OPS, "    db.execute(\"DELETE FROM fct_partner_orders WHERE partition_date = ?\", (day,))\n", ""),
    ("manifest ignores key checksum", OPS, " OR l.key_checksum <> m.key_checksum", ""),
    ("manifest ignores extra files", OPS, "WHERE NOT EXISTS (SELECT 1 FROM file_manifest", "WHERE 0 AND NOT EXISTS (SELECT 1 FROM file_manifest"),
    ("baseline includes incident runs", OPS, " AND b.incident_id IS NULL", ""),
    ("baseline includes calendar days", OPS, "\n AND b.interval_start NOT IN (SELECT day FROM calendar)", ""),
    ("holiday not reported", OPS, "(SELECT holiday FROM calendar WHERE day = r.interval_start)", "NULL"),
    ("severity from the most reversible sink", OPS, "min((SINK_SEVERITY", "max((SINK_SEVERITY"),
    ("pin view ignores the pin", OPS, "WHERE s.mode = 'fail_open' OR f.partition_date <= s.last_complete_date", "WHERE 1"),
    ("freshness counts failed runs", OPS, "WHERE EXISTS (SELECT 1 FROM pipeline_runs WHERE dataset = :dataset AND status = 'success'", "WHERE EXISTS (SELECT 1 FROM pipeline_runs WHERE dataset = :dataset"),
    ("freshness skips a failed interval", OPS, "AND interval_start = c.day AND interval_end = date(c.day, '+1 day'))", "AND interval_start >= c.day)"),
    ("freshness fails open", OPS, "return f\"checker cannot read the run table: {error}\"", "return None"),
    ("breach on the median", OPS, "< p95(remaining_runtimes_min)", "< sorted(remaining_runtimes_min)[len(remaining_runtimes_min) // 2]"),
    ("ticket on any retry", OPS, "retried * baseline_attempts > baseline_retried * attempts", "retried > 0"),
    ("rollup on a day watermark", RESTATE, "HAVING max(f.load_seq) > coalesce(max(r.source_load_seq), -1)", "HAVING max(r.day) IS NULL"),
    ("live run without lookback", RESTATE, "days(today - timedelta(days=LOOKBACK_DAYS)", "days(today - timedelta(days=1)"),
    ("restatement without delete", RESTATE, "    con.execute(\"DELETE FROM fct_orders WHERE day = ?\", [day])\n", ""),
    ("staleness ignores amounts", RESTATE, " OR r.amount_usd <> t.amount_usd", ""),
    ("running total ignores the day before", RESTATE, "[day, day - timedelta(days=1), day]", "[day, day, day]"),
    ("swap keeps the old rows", RESTATE, "    con.execute(\"DELETE FROM fct_orders\")\n    con.execute(\"INSERT INTO fct_orders SELECT * FROM fct_shadow\")", "    con.execute(\"INSERT INTO fct_orders SELECT * FROM fct_shadow\")"),
    ("erasure skips raw", RESTATE, "    if from_raw:\n        con.execute(\"DELETE FROM orders WHERE order_id = ?\", [order_id])\n", ""),
]


def verdict(name: str, script: str, old: str, new: str) -> str:
    text = (HERE / script).read_text(encoding="utf-8")
    if text.count(old) != 1:
        return f"edit not applied ({text.count(old)} matches)"
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch) / script
        shutil.copy(HERE / OPS, Path(scratch) / OPS)
        shutil.copy(HERE / RESTATE, Path(scratch) / RESTATE)
        copy.write_text(text.replace(old, new), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", str(copy)], capture_output=True, text=True, timeout=300)
    if done.returncode == 0:
        return "survived"
    return "killed: " + (done.stderr.strip().splitlines() or ["exit " + str(done.returncode)])[-1][:120]


def main() -> int:
    results = [(name, verdict(name, script, old, new)) for name, script, old, new in MUTANTS]
    for name, outcome in results:
        print(f"{name}: {outcome}")
    alive = [name for name, outcome in results if not outcome.startswith("killed")]
    print(json.dumps({"mutants": len(results), "killed": len(results) - len(alive), "not_killed": alive}))
    return 1 if alive else 0


if __name__ == "__main__":
    sys.exit(main())
