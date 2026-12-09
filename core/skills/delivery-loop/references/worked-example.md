# Worked example: one batch through the delivery loop

Batch `s2-incremental` of the orders pipeline: replace a nightly full reload of `stg_orders` with a watermark-driven incremental load. Stack: Python 3.13, stdlib `sqlite3` (SQLite 3.45), pytest 9, ruff 0.16, pyright 1.1.414. Tier: Standard (new load path, `pipeline_state` table is new, no existing state to migrate).

## 1. `done.md`, written before any code (step 0)

```markdown
# done.md - s2-incremental
Goal: a rerun-safe incremental load of raw_orders into stg_orders that keeps the latest version of each order.
Out of scope: late rows older than the watermark (lookback window is s3); Postgres target (s4); backfill CLI.

## Units and acceptance checks
U1 sql/staging/stg_orders_upsert.sql
  - latest updated_at wins per order_id; ties broken by ingest_id
  - an older version arriving later never overwrites a newer one
U2 src/orders_pipeline/load.py run_incremental()
  - rows and watermark commit or roll back together
  - rerun with no new raw rows writes 0 rows and keeps the watermark
U3 scripts/load_incremental.py + `make load`
  - one command on an empty data/orders.db creates tables and prints "watermark A -> B, rows written N"

## Review checklist
- SQL in sql/<stage>/*.sql, parameters bound, no string-built SQL (project rule)
- every test seen failing against broken code; red/green output saved under results/s2/run/
- lessons.md L1 (UTC ISO-8601 with Z everywhere), L2 (no bare except)
```

The builder brief links this file; reviewers get the same file and may block only on it or on a bug with a concrete failing case.

## 2. Fast check first (step 3)

```make
check:  ## fast check: lint, format, types, unit tests (< 1 min)
	ruff check . && ruff format --check . && pyright && pytest -m "not integration"
```

`time make check` on the finished batch: 1.4 s. Docker-backed tests carry `@pytest.mark.integration` (registered under `[tool.pytest.ini_options] markers`, required by `--strict-markers`) and stay out of the fast check.

## 3. Failing test first, then prove it can fail (step 3)

U2 RED was seen first, but the first version of the failure-path test broke the SQL file so the upsert raised before any write. Mutation: replace `with conn:` by `if True:` (no transaction). The old test still passed (`1 passed`), so it could not detect the defect it was named after. Rewritten so the failure happens after the upsert has written rows:

```python
def test_failed_state_write_rolls_back_staged_rows(conn):
    add(conn, "o1", 100, "2026-11-20T10:00:00Z")
    run_incremental(conn, SQL_DIR)
    add(conn, "o2", 200, "2026-11-20T12:00:00Z")
    conn.execute(
        "CREATE TRIGGER fail_state BEFORE UPDATE ON pipeline_state"
        " BEGIN SELECT RAISE(ABORT, 'state write failed'); END"
    )
    with pytest.raises(sqlite3.IntegrityError, match="state write failed"):
        run_incremental(conn, SQL_DIR)
    assert conn.execute("SELECT watermark FROM pipeline_state").fetchone() == (
        "2026-11-20T10:00:00Z",
    )
    assert staged(conn) == [("o1", 100, "placed")]
```

Same mutation against the new test:

```text
>       assert staged(conn) == [("o1", 100, "placed")]
E       AssertionError: assert [('o1', 100, ...00, 'placed')] == [('o1', 100, 'placed')]
E         Left contains one more item: ('o2', 200, 'placed')
1 failed, 4 passed in 0.04s
```

Restored, `make check` green, then looked at the table (`SELECT * FROM stg_orders` after `make load` on a seeded file) before moving to U3.

## 4. Self-review, then one parallel round (step 5)

Builder ran `ponytail-review` on the batch diff: one finding (unused `LoadResult.rows_read`), fixed. Then the code reviewer and the test reviewer ran at the same time on the finished batch:

| ID | Reviewer | Class | Finding | Concrete case |
|---|---|---|---|---|
| B1 | code | blocking | `WHERE r.updated_at > :watermark` drops rows stamped at the watermark that land after the run | run, insert o2 at `10:00:00Z` = watermark, run: o2 missing |
| L1 | code | later | Timestamps compared as text; correct only while every writer emits `YYYY-MM-DDTHH:MM:SSZ` | a `+00:00` writer sorts before `Z` |
| L2 | tests | later | No test for an empty `raw_orders` on first run | - |

Only B1 is fixed now. L1 and L2 go to the follow-up list in `STATE.md`.

## 5. Fix the class (step 5)

Pattern: strict `>` against a stored watermark. Search, not just the reported line:

```bash
grep -rnE 'updated_at\s*>\s*:watermark' sql/
# sql/staging/stg_orders_upsert.sql:16
# sql/staging/stg_refunds_upsert.sql:9
```

Both changed to `>=`; the `ON CONFLICT ... WHERE excluded.updated_at > stg_orders.updated_at` guard makes the boundary re-read a no-op. The reproduction test went red first, then green. A check that catches the class next time:

```python
STRICT_WATERMARK = re.compile(r"updated_at\s*>\s*:watermark")


def test_no_model_filters_strictly_after_the_watermark():
    offenders = [
        f"{path.relative_to(SQL_DIR)}:{n}"
        for path in sorted(SQL_DIR.rglob("*.sql"))
        for n, line in enumerate(path.read_text().splitlines(), start=1)
        if STRICT_WATERMARK.search(line)
    ]
    assert offenders == [], "use >= :watermark with an idempotent upsert (lessons.md L3)"
```

Proved by adding a model with `> :watermark`: `1 failed, 5 passed`; removed it: `6 passed`.

## 6. Scoped re-review and close (steps 5, 6)

The code reviewer checked only the fix diff and B1: closed. Round count: 2 of at most 2. Close: full `pytest` (6 passed), goal check, `lessons.md` and `STATE.md`.

Goal check: the goal says "rerun-safe" and "latest version"; tests cover rerun (U2), latest-wins (U1) and boundary rows (B1). The U1 check "an older version arriving later never overwrites a newer one" holds, but its test could not be made to fail: the watermark filter hides the late row before the conflict guard sees it. Reported as unproven rather than passed; it becomes provable when s3 re-reads older rows. Nothing built outside `done.md`. No drift.

`lessons.md` (second time this class appeared, after the s1 `> last_run_at` bug, so step 6 applies):

```markdown
L3 (s2, B1) Watermark filters use >= with an idempotent upsert, never >. Check: tests/test_sql_rules.py.
   Added to done.md review checklist for s3.
```

`STATE.md`:

```markdown
# STATUS - orders-pipeline
Updated: 2026-11-28T15:40Z
Done: s2-incremental U1-U3; B1 fixed in both staging models; 6 tests; 5 seen failing on broken code, test_late_older_version_does_not_overwrite_newer unproven (no single mutation fails it in s2).
In progress: none
Next: s3 lookback window - start at src/orders_pipeline/load.py:27 (watermark read); write done.md first.
Open blocking: none
Follow-up: L1 normalize timestamps on ingest (sql/schema/001_tables.sql:7); L2 empty first-run test.
```

The main session's Stop gate requires this file to be edited after the last code edit whenever `STATE.md` exists, so it is the final write of the batch.

Checked: ran the U2 transaction mutation against the old and new failure tests, the B1 reproduction, the strict-watermark rule test red and green, `make check` and its timing, on a scratch copy of the project.
