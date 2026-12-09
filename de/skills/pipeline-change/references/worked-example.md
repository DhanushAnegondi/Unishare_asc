# Worked example: a pandas daily job moved to DuckDB SQL

The old job `legacy/fees_daily.py` reads each new file in `raw/fees/` after `state/cursor.json`, sums fees per
merchant with pandas, ranks merchants by fee total with ties left in set order, stamps `built_at` from the clock,
appends to SQLite `out/legacy.db` and advances the cursor. `refund_of` holds transaction ids above 2^53 with blanks.
The new job `fees_daily_sql.py` does the same in one DuckDB statement per run, with an explicit column list and the
rank tie broken by merchant. Both files, the generator and every assertion below are in
`tests/de/test_pipeline_change.py` (`test_worked_example_fees`, `test_worked_example_interval_profile`,
`test_worked_example_fork`). From the working directory, `python tests/de/test_pipeline_change.py frozen` writes
`frozen/`, the fork workspaces `legacy_full/` and `forksnap/`, `reset.py` and `gate.py` beside it.

Frozen input (copied once, both arms read the copy): 2026-10-29 (18 rows), 2026-10-30 (20 rows, late rows booked on
earlier days), 2026-10-31 (34 rows, month end, largest), 2026-11-01 (empty). 2026-11-02 (18 rows) is held back for
the cutover run.

## 0. Profile the intervals

```
python -c "import duckdb; print(duckdb.sql(open('frozen/profile.sql').read()).fetchall())"
```

Result: `[('2026-10-29', 18, 0), ('2026-10-30', 20, 6), ('2026-10-31', 34, 0)]`: file day, rows, rows booked on another
day. Only 2026-10-30 holds late rows, 2026-10-31 is the month end and the largest day, and 2026-11-01 has a header and
no rows, so it is the empty day. The input has no deletes and no daylight-saving day, and says so. The diff intervals are
2026-10-30, 2026-10-31 and 2026-11-01; 2026-10-29 is the first interval end to end.

## 1. Noise: old against old

```
PYTHONHASHSEED=1 python run1/legacy/fees_daily.py run1
PYTHONHASHSEED=2 python run2/legacy/fees_daily.py run2
python parity_diff.py run1/out/legacy.db::merchant_fees_daily run2/out/legacy.db::merchant_fees_daily --key fee_day,merchant
```

Result (exit 1): 34 rows each side, `except_all` 34 both ways, no key differences, mismatches `built_at` 34 rows and
`rank` 3 rows: 2026-10-31 M01, M03, M05. The query for ties in the old output returns 9 keys in 4 groups (2026-10-30
M05/M09 at 1.35 and M04/M07 at 0.25; 2026-10-31 M02/M08 at 0.65 and M01/M03/M05 at 0.25).

Noise list, written before any new code: `built_at` is a clock, ignored by name. `rank` is tie order taken from set
iteration, which changes per process; it is a defect in the old job, reported to the owner with the 9 keys. The column
stays in the comparison on every untied key.

## 2. Tolerances, written before the first new-against-old diff

| Column | Rule |
|---|---|
| fee_day, merchant | key, exact |
| txns, last_refund_of | exact |
| fee_total | exact at cents: `--cast "fee_total=DECIMAL(18,2)"`, because the old side is REAL and the new side DECIMAL |
| rank | exact on untied keys |
| built_at | ignored (clock) |

Without the cast the tool refuses: `lossy_comparisons` `fee_total: [DOUBLE, DECIMAL(38,2)]`, exit 1.

## 3. Ladder: one interval end to end

```
python new/fees_daily_sql.py new incremental 2026-10-29
python parity_diff.py "run1/out/legacy.db::select * from merchant_fees_daily where fee_day = '2026-10-29'" new/out/new.duckdb::merchant_fees_daily --key fee_day,merchant --ignore built_at --cast "fee_total=DECIMAL(18,2)"
```

Engine counters printed by the run: `bytes_read` 950 (the file is 950 bytes), `rows_scanned` 31 for 18 rows, so
`rows_scanned` is not used as a cost. Diff: 8 rows each side, `except_all` 0 both ways, exit 0.

## 4. All frozen days

`python new/fees_daily_sql.py new incremental` (reads 2026-10-30 to 2026-11-01, `bytes_read` 4512), then the same diff
on the whole table: 34 rows each side, `except_all` 2 both ways, only mismatch `rank` on 2026-10-30 M05 and M09, both
tie keys the noise pair had not caught (old ranks M09 7, M05 8; new ranks by merchant). With `--where` excluding the
tie keys and `rank` compared: zero. With all keys and `--ignore rank`: zero.

`gate.py` is that comparison as the committed diff: keys, cast, ignored clock and the tie query sit inside it, it runs
both zero diffs and exits 0 only when both are zero, and the dual run reruns it every day.

## 5. Cutover day: state carried over

The old cursor reads `{"last_day": "2026-11-01"}`; it is copied into the new job's state before 2026-11-02 lands.
The new run reads one file (`bytes_read` 1014), the table holds 8, 10, 16 and 8 rows for 2026-10-29, 10-30, 10-31 and
11-02, and the cursor advances to 2026-11-02. Against the old job run on the same day (`legacy_full/`, hash seed 1):
31 untied rows with `rank` compared, zero; 42 rows with `rank` ignored, zero. The new 2026-11-02 output has one more
tie (M05/M07 at 2.00).

## 6. Fork: rebuild against incremental

```
python fork_record.py --arm "rebuild=python forkw/fees_daily_sql.py forkw rebuild" --arm "incremental=python forkw/fees_daily_sql.py forkw incremental" --arm "booked_day=python forkw/fees_daily_sql.py forkw booked_day" --metric bytes_read --runs 3 --reset "python reset.py" --check "python gate.py legacy_full/out/legacy.db forkw/out/new.duckdb" --cache warm --reverse-if "a source starts correcting loaded days"
```

`forksnap/` holds history through 2026-11-01 loaded, cursor 2026-11-01 and 2026-11-02 waiting; `reset.py` copies it to
`forkw/` before every run; `gate.py` runs the two zero diffs of step 5. `booked_day` groups by booking date instead of
file day.

| Arm | bytes_read per run | cpu_time median (spread), s | Contract |
|---|---|---|---|
| rebuild | 8582, 8582, 8582 | 0.0120 (0.0018) | kept |
| incremental | 1014, 1014, 1014 | 0.0048 (0.0024) | kept |
| booked_day | 8582 (one run) | 0.0130 (one run) | dropped after run 1 |

Rebuild read 8,582 bytes for 4,766 bytes of files, so the counter is compared between arms, never against file size.
These counters come from DuckDB 1.5.3; DuckDB 2.0.1 reports 9,532 for the same rebuild, so both arms of one fork run
on one engine version.
`booked_day` is wrong where late rows are filed: its diff restricted to 2026-10-31, a day without late rows, is zero,
so a diff on a quiet interval would have kept it. Decision line printed for the notebook:

```
bytes_read, warm cache: rebuild median 8582 spread 0; incremental median 1014 spread 0; booked_day dropped (output breaks the contract). Keep incremental (beyond spread). Reverse if a source starts correcting loaded days.
```

## Ran / did not run

- Ran: every command above, in PowerShell (shown in POSIX form, script paths shortened); the numbers are the printed
  output. `test_worked_example_fees` asserts the row counts, the noise columns and keys, the counters of step 3, the
  zero diffs of steps 4 and 5 and the quiet-day diff of `booked_day`; `test_worked_example_interval_profile` asserts
  step 0; `test_worked_example_fork` asserts the three arms' bytes, the dropped arm and the winner.
- Ran: the `cpu_time` fork as a second invocation; the table quotes it.
- Did not run: a daylight-saving day or a day with deletes (the input has neither), a dual run over consecutive days,
  and any scale run larger than 5 days. The view swap ran on its own in `test_parity_diff[view_swap_repoints_every_reader_in_one_statement]`.
