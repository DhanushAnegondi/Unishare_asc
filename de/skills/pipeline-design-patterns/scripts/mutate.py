import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LATEST_ORDER = "PARTITION BY order_id ORDER BY source_lsn DESC) AS rn"

HELD_CONDITION = ("HELD = (\"topic_partition NOT IN (SELECT topic_partition FROM bronze WHERE batch_id GLOB :batch\"\n"
                  "        \" AND op NOT IN ('c', 'r', 'u', 'd'))\")\n")

DRILL = ("cdc_apply_drill.py", [])
FILES = ("file_ledger_drill.py", [])
LOOKBACK = ("lookback_cost.py", ["--changes", "20000", "--hours", "48", "--arms", "60:0,60:30"])

MUTANTS = {
    "order_by_event_time": (DRILL, [(LATEST_ORDER, "PARTITION BY order_id ORDER BY ts_ms DESC, kafka_offset DESC) AS rn")],
                            "FAIL case_tie_on_event_time_goes_to_the_higher_log_position"),
    "order_by_ts_then_lsn": (DRILL, [(LATEST_ORDER, "PARTITION BY order_id ORDER BY ts_ms DESC, source_lsn DESC) AS rn")],
                             "FAIL case_reemitted_event_with_a_later_timestamp_does_not_win"),
    "order_by_offset": (DRILL, [(LATEST_ORDER, "PARTITION BY order_id ORDER BY kafka_offset DESC) AS rn")],
                        "FAIL case_moved_partition_offsets_do_not_order_events"),
    "no_log_position_guard": (DRILL, [("WHERE excluded.source_lsn > silver.source_lsn\n", "\n")],
                              "FAIL case_delete_then_older_update_stays_deleted"),
    "placeholder_written": (DRILL, [("CASE WHEN l.notes IS NOT :placeholder THEN l.notes WHEN", "CASE WHEN 1 THEN l.notes WHEN")],
                            "FAIL case_placeholder_keeps_the_last_real_value"),
    "placeholder_on_first_event": (DRILL, [("WHEN n.order_id IS NOT NULL THEN n.notes END",
                                            "WHEN n.order_id IS NOT NULL THEN n.notes ELSE :placeholder END")],
                                   "FAIL case_first_event_placeholder_is_marked_missing"),
    "quarantine_and_continue": (DRILL, [(HELD_CONDITION, "HELD = \"op IN ('c', 'r', 'u', 'd')\"\n")],
                                "FAIL case_undecodable_event_stops_the_partition"),
    "count_identity_unchecked": (DRILL, [("    if keys != live + deleted:\n", "    if False:\n")],
                                 "FAIL case_a_held_partition_fails_the_count_identity"),
    "ledger_on_name": (FILES, [("return f\"{path}|{len(data)}|{hashlib.sha256(data).hexdigest()}\"", "return path")],
                       "FAIL case_corrected_redrop_replaces_the_first_drop"),
    "complete_when_present": (FILES, [("if present >= set(manifest):", "if present:")],
                              "FAIL case_partial_set_is_not_published"),
    "window_without_lookback": (LOOKBACK, [("AND c.stamped_at >= r.t - INTERVAL {cadence + lookback} MINUTE",
                                            "AND c.stamped_at >= r.t - INTERVAL {cadence} MINUTE")], "arms off the model"),
    "reads_uncommitted_rows": (LOOKBACK, [("ON c.committed_at <= r.t AND ", "ON ")], "arms off the model"),
}


def run_mutant(name):
    (script, args), replacements, _ = MUTANTS[name]
    text = (HERE / script).read_text(encoding="utf-8")
    for old, new in replacements:
        if old not in text:
            raise SystemExit(f"{name}: anchor missing in {script}: {old.strip()[:70]}")
        text = text.replace(old, new)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / script
        path.write_text(text, encoding="utf-8")
        return subprocess.run([sys.executable, "-I", str(path), *args], capture_output=True, text=True, timeout=600)


def killed(name):
    done = run_mutant(name)
    return done.returncode != 0 and MUTANTS[name][2] in done.stdout, done


def main(names):
    survivors = []
    for name in names or MUTANTS:
        dead, done = killed(name)
        evidence = MUTANTS[name][2] if dead else (done.stdout.strip().splitlines() or [done.stderr.strip()])[-1]
        print(f"{'killed' if dead else 'SURVIVED'} {name}: {evidence}")
        if not dead:
            survivors.append(name)
    print(f"{len(names or MUTANTS) - len(survivors)} killed, {len(survivors)} survived")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
