---
name: pipeline-change
description: Prove a refactor, migration or upgrade by diffing old and new on frozen input; pick designs by measured runs. Use for refactors, engine moves, bake-offs.
---
# Pipeline change

Decides when a changed pipeline still returns the old rows, how state and readers move at cutover, and how designs are chosen by measurement. Restating history: `pipeline-operations`.

## Refuse
- A soak period in place of a diff: quiet dashboards prove nobody read the changed rows. Lifts never; an output with no key diffs its per-interval totals.
- A benchmark on generated data when a real sample exists. Lifts when the sample cannot leave its store; the generator copies its measured key skew, null rate and row width.
- A rewrite and a behaviour fix in one change: the fix's diff rows hide the rewrite's. Lifts when the old code can no longer run; diff against its last captured output.
- A bake-off whose arms were not checked for equal output. Lifts for arms meant to differ, with the accepted difference written as a tolerance first.

## Rules
1. Noise first: old against old in two processes on one frozen copy of the input (a table read twice is two inputs), before new code. A column differing on every row is a clock: ignore it by name, then check the next run keeps earlier rows' values. A column differing on some keys is nondeterministic logic (a tie in hash order): send those keys to the owner, never drop the column. A later mismatch on a key the tie query lists is noise. Check: noise report first.
2. Inventory the old job's writes from its code (tables, files, cursors, high-water marks, state a reader polls) and grep for each reader. The new job keeps every write and its meaning: a dropped one breaks a reader silently, as a consumer polling a cursor nobody writes. The first new run starts from the old state; its own default reloads (duplicates) or skips. A shadow run writes under its own root, never behind a flag that turns a write off: the flag is forgotten at cutover. Check: old path, new path, reader per write.
3. Profile each interval before picking: rows, rows whose event time falls outside it (late), deletes, distinct keys. Old and new can file a late row under different intervals, shown only by an interval holding late rows. Diff one interval per class found, plus month end, a daylight-saving day, the largest and an empty one; name each class absent.
4. Write tolerances per column before the first diff: exact for keys, counts, ids and money; an absolute bound only for a float column, with its reason. A bound chosen after the diff is a behaviour change: 0.01 hid a half-up to half-even rounding change.
5. Compare at a type that holds every value. An integer against a float compares as floats, where 2^53+1 equals 2^53; `parity_diff.py` refuses any exact-against-float pair until `--cast` names the exact type. Upstream too: a CSV read without a column list made money DOUBLE and 31 of 108 rows stopped matching. Check: `lossy_comparisons` is empty.
6. The diff is key-level and symmetric: `except all` both ways (set `except` drops a duplicated row), keys on one side only, duplicate keys, mismatches per column with sample keys; a non-zero diff is a behaviour change the owner decides. Commit it as a script holding keys, casts, tolerances and the tie query: the dual run reruns it daily, and a diff typed once proves one day. Check: the script exits 0.
7. Run the new job twice on one interval: a retry doubles the interval unless the second run changes only clocks. Check: the diff script between the runs exits 0.
8. Cutover, a file written before the dual run: start and end date, N days reaching the first month end and at least 7 so each weekday runs; rollback when the committed diff exits non-zero; the repoint command per reader, who reads a view or alias. Old code stays until the end date.
9. Cost comes from engine counters (bytes read, files rewritten, CPU seconds), not a stopwatch. Calibrate per arm shape: rows-scanned said 31 for 18 rows; bytes read matched one file but was 8,582 for five files of 4,766 bytes: compare arms, never counter to size.

## Forks to measure
Protocol for every fork step:
1. Each run of each arm passes the parity diff; a failing arm is dropped however cheap.
2. At least three runs per arm, each reset to the same frozen state; cache state stated.
3. A difference inside the run-to-run spread is a tie, kept by the arm with fewer moving parts, listed first; beyond it, lower median wins.
4. Run where the cost model says the arms diverge; count state to carry and files to compact.
5. `fork_record.py` prints arms, numbers, winner and reverse trigger as a notebook `decision`.

Own fork: rebuild against incremental, on bytes read. Rebuild re-reads loaded intervals, so a corrected file rewrites history an append-only old job kept: owner's call unless delivered files never change.

## Checklist
- [ ] Noise report names each differing column and key with its cause; only clocks ignored; tie keys to the owner
- [ ] Write inventory: old path, new path, reader
- [ ] Interval profile; each risk class has an interval or is absent
- [ ] Committed diff script holds tolerances and casts, exits 0 per interval
- [ ] Two runs of one interval differ only in clocks
- [ ] Cutover file: dates, N, trigger, repoint commands; old code present
- [ ] Fork record: three runs per arm, spread, winner, reverse trigger
- [ ] Files you wrote hold no comment (`#`, `--`, inline) and no docstring: grep before you finish; reasons go in the reply

## References
[Worked example](references/worked-example.md): a pandas job moved to DuckDB SQL. [Failure modes](references/failure-modes.md).

```
python ${CLAUDE_SKILL_DIR}/scripts/parity_diff.py OLD.db::t NEW.duckdb::t --key k1,k2 --ignore clock --cast "c=DECIMAL(18,2)"
python ${CLAUDE_SKILL_DIR}/scripts/fork_record.py --arm "a=CMD" --arm "b=CMD" --metric bytes_read --reset CMD --check CMD --cache warm --reverse-if "..."
```
