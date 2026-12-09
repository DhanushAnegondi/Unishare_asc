# Worked example: one bounded brief, from intake to handoff

A `etl-developer` worker receives a bug-fix brief on a small orders pipeline (Python 3.13, stdlib `sqlite3` with SQLite 3.45, pytest 9, ruff 0.16, pyright 1.1.414). The same project appears in the other `core` worked examples.

## Input

```text
Goal: rows with updated_at equal to the watermark that arrive in a later batch load into stg_orders; reruns stay idempotent.
Root: ~/code/orders-pipeline
Owns: sql/staging/stg_orders_upsert.sql, tests/test_load.py
Check: `make check` -> exit 0
Context: sql/staging/stg_orders_upsert.sql:14 "WHERE r.updated_at > :watermark"
Context: done.md:22 "late data older than the watermark is out of scope"
Return: handoff
Budget: 40 tool calls
Tier: Standard, bug fix in one SQL model
```

## Decisions

| Step | Decision | Rule |
|---|---|---|
| Intake | Brief is 9 lines with every required label and the quoted lines it needs. Accept; no ticket needed for Standard. | Assignment |
| Before editing | The SubagentStart hook printed the pstack path; Read `.../pstack/<version>/skills/poteto-mode/SKILL.md` and follow the bug-fix playbook. The stop gate blocks once if this Read is missing. | Required tools: pstack |
| Inspect | Read the SQL, `load.py` and tests before touching anything. `WHERE r.updated_at > :watermark` drops a row stamped exactly at the watermark that lands after the previous run. | Assignment |
| Problem outside owned paths | `sql/staging/stg_refunds_upsert.sql:9` has the same `>`. Report it, do not edit it. | Raise problems: Errors |
| Bad practice seen | `scripts/backfill.py:14` builds `f"DELETE FROM {table} WHERE ..."` from a CLI argument. Report with `path:line`. | Raise problems: Bad practice |
| Order | Bug fix: reproduce with a failing test first, then fix. Then prove the existing tests can still fail. | Verification |
| Fix | `>` to `>=`. The re-read of boundary rows is a no-op because the conflict guard is `WHERE excluded.updated_at > stg_orders.updated_at`. | Smallest complete change (ponytail) |
| Edit tool | Use Edit, not `sed -i` in Bash: the gate only sees Edit/Write/NotebookEdit, so a shell edit silently skips the review and check requirements. | Work and authority |
| Self-review | `ponytail-review` on the diff before returning. | Handoff |

## Reproduce, fix, prove

Failing test added first (`tests/test_load.py`):

```python
def test_row_at_watermark_arriving_in_a_later_batch_is_loaded(conn):
    add(conn, "o1", 100, "2026-11-20T10:00:00Z")
    run_incremental(conn, SQL_DIR)
    add(conn, "o2", 200, "2026-11-20T10:00:00Z")  # same timestamp as the watermark
    run_incremental(conn, SQL_DIR)
    assert staged(conn) == [("o1", 100, "placed"), ("o2", 200, "placed")]
```

Against the unfixed SQL (`PYTHONPATH=src python3 -m pytest`):

```text
>       assert staged(conn) == [("o1", 100, "placed"), ("o2", 200, "placed")]
E       AssertionError: assert [('o1', 100, 'placed')] == [('o1', 100, ...00, 'placed')]
E         Right contains one more item: ('o2', 200, 'placed')
tests/test_load.py:63: AssertionError
1 failed, 4 passed in 0.04s
```

The fix, in `sql/staging/stg_orders_upsert.sql`:

```sql
    FROM raw_orders AS r
    WHERE r.updated_at >= :watermark
)
WHERE rn = 1
ON CONFLICT (order_id) DO UPDATE SET
    customer_id = excluded.customer_id,
    amount_cents = excluded.amount_cents,
    status = excluded.status,
    updated_at = excluded.updated_at
WHERE excluded.updated_at > stg_orders.updated_at;
```

After the fix: `5 passed in 0.02s`. Mutation check on an existing test: change `ORDER BY r.updated_at DESC` to `ASC`, run, restore:

```text
E       AssertionError: assert [('o1', 100, 'placed')] == [('o1', 150, 'paid')]
tests/test_load.py:38: AssertionError
1 failed, 4 passed in 0.02s
```

The failure is an `AssertionError` in the targeted test, not an import or syntax error, so the mutation proves the test. Rerun after restoring: `5 passed`.

## What the stop gate checks for this worker

`plugins/core/hooks/gate.js` runs on SubagentStop. For edits to code files (`.sql` counts) made since the latest user prompt it requires: a Read of `poteto-mode/SKILL.md` (when pstack is installed), a foreground check command after the last edit (`pytest`, `ruff`, `pyright`, `make check`, `npm test` and similar; a piped `pytest | tail` still counts), and a `ponytail-review` or `code-review` Skill call or a `*reviewer` subagent after the first edit. Run against a transcript with the edit and `pytest -q | tail -3` but no Read or review, it returned:

```text
Code changed but these are missing:
- Read the pstack poteto-mode SKILL.md and follow its playbook.
- Run ponytail-review on the change and fix what it finds.
```

It blocks once (`stop_hook_active` lets the second stop through), so the reply after a block must contain the whole report again. On the main session's Stop it also requires an edit to `STATE.md` or `handoff.md` after the last code edit when `STATE.md` or `ledger/` exists in the working directory.

## Produced artifact: the handoff

Appended under the ticket's `## Comments`, in the [handoff shape](../assets/templates/handoff.md) (9 lines of 15 allowed):

```text
Status: done
Changed: sql/staging/stg_orders_upsert.sql, tests/test_load.py
Checks: `make check` -> exit 0, 5 passed @ 9e3cc36 (ruff, format, pyright, pytest)
Test: tests/test_load.py::test_row_at_watermark_arriving_in_a_later_batch_is_loaded RED assert [o1] == [o1, o2] -> GREEN 5 passed
Test: mutation ORDER BY DESC to ASC RED test_keeps_latest_version_per_order failed -> GREEN restored, 5 passed
Problems noticed: sql/staging/stg_refunds_upsert.sql:9 same > watermark bug
Problems noticed: scripts/backfill.py:14 DELETE built with an f-string from a CLI argument (injection, wrong table)
Open: chose >= with the existing conflict guard over an (updated_at, ingest_id) watermark, which changes pipeline_state and is High
Open: older late rows still skipped, out of scope per done.md:22; next: orchestrator assigns stg_refunds_upsert.sql:9 the same fix and test
```

`done`, not `blocked`: the owned work is complete. The same defect in a file this worker may not touch goes under `Problems noticed` and `Open`.
Checked: ran the reproduction test against `>` and `>=`, the ORDER BY mutation, `make check` (ruff check, ruff format --check, pyright, pytest) on a scratch copy of the project; ran `gate.js` `decide()` on synthetic transcripts for the blocked output.
