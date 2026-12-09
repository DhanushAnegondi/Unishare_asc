---
name: python-standards
description: Typed boundaries, adapters, resumable loads and packaging for pipeline Python. Use when writing or reviewing loaders, clients or CLIs.
---
# Python standards for pipelines

Decides how pipeline Python types input, writes, resumes, reports outcomes and ships. Tests that prove a load: `pipeline-testing`. Old equals new: `pipeline-change`.

## Refuse
- An async or threaded client for a cursor-paged API: the next cursor comes with the page. Lifts when the API pages by key or time range.
- A retry library around a non-idempotent call. Lifts when the server enforces an idempotency key.
- A bare `except` or `except Exception` that continues: a contract break becomes missing rows. Row failures are typed rejects.
- A fix that lets one bad record stop the run, or skips rejects with no threshold: half a feed lost exits 0. Lifts when the owner accepts it in the reply.
- A money, id or status rule called a follow-up before counting the rows it damages (money: `python scripts/float_drift.py <feed dir>`). Lifts when the count is 0.
- Comment lines or docstrings in code you write: the reason goes in a name, a test id or the reply.

## Rules
1. Before the fix, the failing input becomes a test, run on the unchanged code; the reply quotes its `FAILED` line. A test not seen failing proves nothing; one importing a name the unchanged code lacks errors at collection (exit 2): reach new behaviour through `load`, the CLI exit code and the tables.
2. Ids, postcodes and codes are `str`: a lax `int` turns `"00042"` into 42; pandas reads an id column holding one blank as float64: 9007199254740993 becomes ...992. Times are `AwareDatetime`; plain `datetime` takes a naive string. Open end dates are `date`: below pandas 3, 9999-12-31 overflows.
3. Money is `Decimal` from text: `json.loads(raw, parse_float=Decimal)`, then `model_validate`; `model_validate_json` stored 4567890123456789.12 as ...789. `decimal_places` equals the column scale: `numeric(18,2)` stores 19.905 as 19.91 without error. SQLite `real`, `numeric` and `decimal(18,2)` columns store that text as ...789 and sqlite3 cannot bind `Decimal`: keep text or integer cents there.
4. A vendor code set lands as raw text plus our enum with `UNKNOWN` and a per-run counter; a new mapping is then an update, not a re-extract. A closed `Literal` rejects next month's value. Flip: a set we own is a closed `StrEnum`.
5. A `missing` error's text holds the whole record and `log.exception` prints the chained cause: every model whose error can reach a log or traceback sets `hide_input_in_errors=True` (`errors()` keeps it). The leak test drives the failure path through the logger and greps a fragment: the error truncates the record.
6. The write carries a newer-than guard on `(updated_at, sequence)`; on the timestamp alone a tie goes to arrival order. One contract suite runs over the fake, which enforces the same guard, and every adapter. A set-based write dedupes the batch first: Postgres fails the statement, MySQL applies repeats in row order. MySQL `on duplicate key update` assigns left to right: guard columns last.
7. Resume cursor and watermark are two values. A finished run clears the cursor and stores the max committed version, read next run minus the lookback. The checkpoint moves only after the page's commit; a crash between them replays one page, which the guard absorbs.
8. Reject threshold over the run with a floor: fail when `rejected >= min_rejects and rejected > ratio * total`, ratio from the trailing reject rate; with none, a named constant the reply hands the owner as the loss accepted. Rejects turn non-fatal in the same change as this threshold. A paged run has no total until its last page: mid-run use the larger of `rows_in` and the last run's `rows_in` (a first run has none), judge again on its own total at the end. Rejects hold position, loc and error type, never the payload.
9. Exit codes are the scheduler's contract: 0 done; 75 retry (cursor kept); 65 do not retry; 3 partial (deadline between pages). One code for all retries a contract break.
10. A retry decorator on a generator never retries a failure mid-iteration: decorate the per-page call, or exit 75.
11. Tests run in production's transaction mode and read through a second session. psycopg `conn.transaction()` inside an open implicit transaction is a savepoint: another session saw 0 rows.
12. Names from config go through `psycopg.sql.Identifier`, or a whitelist on MySQL: an f-string failed on `orders-2026`.
13. Two adapters share a `Protocol`: composition, never a subclass of our own class (framework extension points excepted). One adapter plus a dialect value when only SQL text and type conversion differ.
14. Clients and connections are built in `main()`, not at import: a forked worker inherits the socket.
15. `uv sync --locked` in development and CI; a runtime that installs a requirements file gets `uv export --locked --no-dev`; `requires-python` matches the runtime. Ruff BLE finds Refuse 3, DTZ a naive time, S608 an f-string query.

```toml
[tool.ruff]
line-length = 100
src = ["src"]

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "I", "B", "UP", "S", "BLE", "DTZ", "PTH"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "S603"]

[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]
```

## Forks to measure
- Bulk write: `executemany`, multi-row values, copy or staging then one merge. Metric: seconds per run at the production batch size after one discarded warm-up run, every arm passing the contract suite. Ranges overlap: keep `executemany`.
- Dataframe engine: peak RSS of one full run on the largest partition against the worker's free memory (`scripts/rss.py`); a 1 percent sample times 100 put a 239 MB read at 7.6 GB. Tie keeps the engine in the repo.

## Checklist
- [ ] Reply quotes the new test's `FAILED` line on the unchanged code; that run prints no `ERROR`
- [ ] Per boundary field, stored values that differ from the source text: 0; money: `python scripts/float_drift.py <feed dir>`
- [ ] Tests feed a leading-zero id, an 18-digit JSON amount, a naive time, an unseen status
- [ ] Failure-path log test greps a fragment of a planted email
- [ ] Contract suite over fake and adapters: older replay, time tie, repeated key, second-session count
- [ ] A test kills the run between commit and checkpoint; threshold tests: rejects on the first page, one reject in a small run, every other record malformed exits 65 with the checkpoint kept
- [ ] One process-exit test per exit code
- [ ] `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy` clean
- [ ] Every guard has a mutant killed by a named test (`pipeline-testing` `mutate.py`)
- [ ] `grep -nE '^\s*(#|""")' <files you wrote>` prints nothing

## References
[Worked example](references/worked-example.md): the loader in `assets/orders_loader/`, its mutation run, the bulk-path fork (`scripts/bulk_paths.py`). [Failure modes](references/failure-modes.md).
