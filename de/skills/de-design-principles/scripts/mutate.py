import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION_GUARD = "excluded.row_version > silver_orders.row_version"
KEY_DIFF = "if snapshot > applied:"

DRILL = ("replay_drill.py", [])
REBUILD = ("rebuild_vs_incremental.py", ["--rows", "90000"])
AMPLIFICATION = ("rewrite_amplification.py", ["--rows", "20000", "--rows-per-file", "100,700"])

MUTANTS = {
    "no_guard": (DRILL, [(f"        WHERE {VERSION_GUARD}\n", "")], "FAIL case_replay_of_an_old_batch_keeps_newer_rows"),
    "guard_ge": (DRILL, [(VERSION_GUARD, VERSION_GUARD.replace(">", ">="))], "FAIL case_reextract_is_noop"),
    "guard_on_updated_at": (DRILL, [(VERSION_GUARD, "excluded.updated_at > silver_orders.updated_at")],
                            "FAIL case_interleaved_writers_keep_the_final_row"),
    "per_row_counter": (DRILL, [
        ("row_version INTEGER NOT NULL DEFAULT 0", "row_version INTEGER NOT NULL DEFAULT 1"),
        ("WHEN NEW.row_version = 0", "WHEN 0"),
        ("SET row_version = (SELECT n FROM version_seq) WHERE order_id = OLD.order_id",
         "SET row_version = OLD.row_version + 1 WHERE order_id = OLD.order_id"),
    ], "FAIL case_reinserted_key_after_delete_lands"),
    "checkpoint_before_sink": (DRILL, [(
        "    land(db, batch_id, window_start, end)\n    merge(db, batch_id)\n    if crash_before_checkpoint:\n"
        "        raise WorkerKilled(batch_id)\n    advance(db, end)\n",
        "    advance(db, end)\n    if crash_before_checkpoint:\n        raise WorkerKilled(batch_id)\n"
        "    land(db, batch_id, window_start, end)\n    merge(db, batch_id)\n")],
                               "FAIL case_crash_then_next_interval_loads_the_failed_window"),
    "hwm_no_max": (DRILL, [("SET hwm = max(hwm, ?)", "SET hwm = ?")], "FAIL case_replay_of_an_old_batch_keeps_newer_rows"),
    "checkpoint_from_data_max": (DRILL, [
        (" WHERE updated_at >= ? AND updated_at < ?\")", " WHERE updated_at >= ? AND ? IS NOT NULL\")"),
        ("db.execute(\"UPDATE load_checkpoint SET hwm = max(hwm, ?)\", (window_end,))",
         "db.execute(\"UPDATE load_checkpoint SET hwm = coalesce((SELECT max(updated_at) FROM raw_orders), hwm)\")"),
    ], "FAIL case_future_dated_row_does_not_hide_skipped_days"),
    "no_lookback": (DRILL, [("iso(min(parse(hwm), parse(start)) - LOOKBACK)", "iso(min(parse(hwm), parse(start)))")],
                    "FAIL case_late_commit_inside_lookback_lands"),
    "no_gap_cover": (DRILL, [("min(parse(hwm), parse(start))", "parse(start)")], "FAIL case_skipped_runs_are_covered"),
    "keyset_on_timestamp_only": (DRILL, [("(updated_at, order_id) > (?, ?)", "(updated_at, 0) > (?, ?)")],
                                 "FAIL case_equal_timestamps_across_a_page_boundary"),
    "no_key_diff": (DRILL, [(KEY_DIFF, "if False:")], "FAIL case_hard_delete_reaches_silver"),
    "key_diff_on_replay": (DRILL, [(KEY_DIFF, "if True:")], "FAIL case_replay_neither_resurrects_nor_deletes"),
    "physical_delete": (DRILL, [("UPDATE silver_orders SET is_deleted = 1 WHERE is_deleted = 0 AND order_id NOT IN",
                                 "DELETE FROM silver_orders WHERE order_id NOT IN")],
                        "FAIL case_replay_neither_resurrects_nor_deletes"),
    "controls_from_target": (DRILL, [("FROM src_orders WHERE updated_at < ?)\"",
                                      "FROM silver_orders WHERE is_deleted = 0 AND ? IS NOT NULL)\"")],
                             "FAIL case_loss_beyond_lookback_is_caught_by_reconciliation"),
    "append_on_retry": (DRILL, [("        db.execute(\"DELETE FROM daily_totals WHERE day = ?\", (publish_day,))\n", "")],
                        "FAIL case_retry_replaces_what_the_attempt_wrote"),
    "no_replay_horizon": (DRILL, [("    if parse(run_on) - parse(window_end) > KEY_LIFETIME:\n        raise ReplayTooOld(batch_id)\n",
                                   "")], "FAIL case_replay_past_the_key_lifetime_is_refused"),
    "increment_without_key_diff": (REBUILD, [(
        "    con.execute(\"DELETE FROM fct_guarded f WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.order_id = f.order_id)\")\n",
        "")], "guarded increment diverged"),
    "increment_without_lookback": (REBUILD, [(" - INTERVAL {LOOKBACK_MINUTES} MINUTE", "")], "guarded increment diverged"),
    "increment_keeps_failed_rows": (REBUILD, [("FROM changed WHERE status <> 'failed'\")\n    con.execute(\"DELETE FROM fct_guarded",
                                               "FROM changed\")\n    con.execute(\"DELETE FROM fct_guarded")],
                                    "guarded increment diverged"),
    "linear_amplification": (AMPLIFICATION, [("return (1 - share) ** rows_per_file",
                                              "return max(0.0, 1 - share * rows_per_file)")], "outside tolerance"),
    "first_key_only": (AMPLIFICATION, [("if not changed.isdisjoint(keys):", "if keys[0] in changed:")],
                       "outside tolerance"),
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
