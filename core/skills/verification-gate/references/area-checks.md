# Area checks

Per-area evidence for [SKILL.md](../SKILL.md). Use the project's own task entry points when they exist (`make check`, `just test`, `uv run ...`, `npm run ...`, the CI job's script); the commands below are the defaults when it has none. Each section ends with the negative control that proves the check can fail.

## Code (Python first; same shape for other languages)

| Check | Default command | Evidence to record |
|---|---|---|
| Lint and format | `uv run ruff check .` and `uv run ruff format --check .` | Exit 0; rule set from `pyproject.toml`, not ad hoc flags |
| Types | `uv run pyright` or `uv run mypy <pkg>`, whichever the project configures | Error count 0, or the count unchanged against the base with new code clean |
| Unit tests | `uv run pytest -q` then `uv run pytest --collect-only -q \| tail -1` | Collected, passed, failed, skipped counts and exit status; skips explained |
| Smoke of the entry point | The installed script (`uv run <cli> --help`, then one real call on a fixture), or the app started plus one request (`curl -fsS localhost:<port>/health`) | Exit status and the first lines of output; proves packaging, imports and config load, which unit tests bypass |
| Integration | Real dependencies in containers (Testcontainers, or the project's compose file) | Service image tags; tests that would skip without Docker counted as unrun, not passed |

TypeScript: `npx tsc --noEmit`, the project's linter (`biome check` or `eslint`), `vitest run` or `jest`, then the built entry point. Negative control: break one assertion or revert the fix and see the suite go red with exit 1.

## SQL (target dialect: Postgres or MySQL)

Run against the engine and major version the project deploys to: `postgres:17` or `mysql:8.4` in a container, or the project's dev database. A query that passed on SQLite or DuckDB proves nothing about Postgres or MySQL: types, `NULL` ordering, integer division, collation and `GROUP BY` rules differ.

| Check | How | Evidence |
|---|---|---|
| It runs | `psql -v ON_ERROR_STOP=1 -f model.sql` or `mysql --show-warnings < model.sql` | Exit 0; MySQL warnings read (silent truncation shows only as a warning unless `sql_mode` is strict) |
| Constraints | Primary key, `NOT NULL`, foreign keys and `CHECK` declared in the DDL, then a bad row inserted inside `begin; ... rollback;` | The insert fails with the constraint's name |
| DQ assertions | One query per rule, written to return offending rows: duplicate keys (`group by key having count(*) > 1`), nulls in required columns, orphans (`left join ... where parent.id is null`), out-of-range values, row-count reconciliation against the source | Each returns 0 rows; record the query and the count |
| Plan on large tables | Postgres `EXPLAIN (ANALYZE, BUFFERS)`; MySQL `EXPLAIN ANALYZE` (8.0.18+) or `EXPLAIN FORMAT=TREE`. Wrap writes in a rolled-back transaction | Index use where expected, estimate versus actual rows, no full scan on a table above about 1M rows without a reason |
| Idempotent rerun | Run the load twice for the same interval, then compare with `except` both ways (MySQL before 8.0.31: `left join ... is null`) and counts | 0 rows each way; identical counts |
| Migration | Apply up on a fresh database and on a copy at the current schema; apply down; schema diff (`pg_dump --schema-only`, `mysqldump --no-data`) equals the start | Both directions exit 0; lock behaviour noted (Postgres `CREATE INDEX CONCURRENTLY`; MySQL `ALGORITHM=INSTANT` or `INPLACE`) |

Negative control: insert one duplicate key or one null into the fixture and see the matching DQ query return 1 row.

## Spark

| Check | How | Evidence |
|---|---|---|
| Local run | `SparkSession.builder.master("local[2]")` on a small fixture that holds the edge cases (nulls, duplicates, late rows, a skewed key), session time zone set explicitly (`spark.sql.session.timeZone=UTC`) | Job exit status and output row count |
| Plan | `df.explain("formatted")` on the final DataFrame | Join strategies, number of `Exchange` nodes, pushed filters; a broadcast side small enough for `spark.sql.autoBroadcastJoinThreshold`; no Cartesian product |
| Skew | `df.groupBy(key).count().orderBy(F.desc("count")).limit(10)` on representative data | Top key share; above about 10x the median, salt or rely on AQE skew join and say which |
| Output layout | Count files and partitions written (`spark.read.parquet(path).inputFiles()`, partition directories) | Partition columns as designed; no thousands of small files; `partitionOverwriteMode=dynamic` when overwriting partitions |
| Identical rerun | Run twice into two paths, then `a.exceptAll(b).count()` and `b.exceptAll(a).count()` | Both 0; same row counts |
| Schema | `df.schema` against the declared `StructType` | Equal, including nullability |

Negative control: add a duplicate key to the fixture and see the uniqueness check fail.

## Pipelines

| Check | How | Evidence |
|---|---|---|
| Contract | Input and output schemas validated at the boundary (Pydantic model, contract file, dbt model contract) | Validation run on the fixture; a breaking change fails it |
| Reconciliation | Source versus target for a bounded interval: row counts, distinct keys, sums of money or quantity columns | Equal, or the difference explained row by row |
| Idempotent rerun | Same interval twice | No duplicates; outputs equal |
| Backfill | A past interval reloaded after a newer one | Newer state not overwritten |
| Failure drill | Kill the run between write and commit (or raise at that point), rerun, reconcile | No partial publish; rerun completes; reconciliation equal |
| Freshness and volume | The monitors the pipeline ships with, run once | Alert fires on a stale or empty fixture |

## CI

| Check | How | Evidence |
|---|---|---|
| The gate can fail | Push a branch (or run locally with the same command) with a deliberate break: failing test, lint error, bad DQ row | The required job is red with the expected message |
| It ran where it counts | `gh run list --branch <branch> --limit 5`; `gh pr checks <n>` | Run id, head SHA equal to the PR head, every required check reported (none skipped by a path filter) |
| Same commands as local | Workflow steps call the project's task entry points | The step's command equals the one used for local evidence |
| Services pinned | DB integration jobs use pinned images (`postgres:17`, `mysql:8.4`) with health checks | Image tags in the run log |

A workflow file that parses is not evidence that it runs: until it has run on the hosting platform, record "not run on CI" as a gap.
