# Worked example: the orders pipeline held to project standards

A small data project (Python 3.13, stdlib `sqlite3`, pytest 9, ruff 0.16, pyright 1.1.414) after sprint s2. Each section maps to the numbered sections of the skill. The same project runs through the other `core` worked examples.

## Section 1: everything that runs is in the repo

```text
orders-pipeline/
  pyproject.toml        ruff, pyright and pytest config; markers registered
  compose.yaml          Postgres 16 for integration tests (s4)
  Makefile              one target per scripts/ entry point
  .sqlfluff             dialect = sqlite
  data/                 seed CSVs (synthetic); *.db git-ignored
  sql/schema/           001_tables.sql
  sql/staging/          stg_orders_upsert.sql
  src/orders_pipeline/  load.py (library)
  scripts/              load_incremental.py, build_results.py
  tests/                test_load.py, test_sql_rules.py, CATALOG.md
  results/              s1/, s2/ (goal.md, run/*.out, review.md), index.html
```

```make
.PHONY: check load results
check:    ## standards check, also the fast check
	ruff check . && ruff format --check . && pyright && sqlfluff lint sql/ && pytest
load:     ## scripts/load_incremental.py
	PYTHONPATH=src python3 scripts/load_incremental.py data/orders.db
results:  ## scripts/build_results.py
	python3 scripts/build_results.py
```

`check` chains tools rather than calling a script; it runs no project logic, so the 1:1 rule applies to `load` and `results`. The upsert SQL is read from `sql/staging/stg_orders_upsert.sql` by `load.py`; no SQL string lives in Python except the two one-line state queries next to the transaction they belong to.

Decision: the tempting `docker exec -it pg psql -c "UPDATE ..."` to patch a bad row during s2 was refused. The fix went into `sql/staging/` and reran through `make load`, so the run is reproducible.

## Section 2: tests that break the build, tracked

`tests/CATALOG.md`:

```markdown
| Test | Behavior | Break it catches | Layer | Sprint | Status |
|---|---|---|---|---|---|
| test_keeps_latest_version_per_order | latest updated_at wins per order_id | ORDER BY ... DESC -> ASC | unit | s2 | seen failing, passing |
| test_rerun_without_new_rows_changes_nothing | rerun writes 0 rows, keeps watermark | conflict guard removed; watermark not advanced | unit | s2 | seen failing, passing |
| test_late_older_version_does_not_overwrite_newer | older version arriving later is ignored | none found in s2 | unit | s2 | passing, never seen failing: unproven |
| test_row_at_watermark_arriving_in_a_later_batch_is_loaded | boundary rows load | >= -> > (bug B1) | unit | s2 | seen failing, passing |
| test_failed_state_write_rolls_back_staged_rows | rows and watermark commit together | `with conn:` removed | unit | s2 | seen failing, passing |
| test_no_model_filters_strictly_after_the_watermark | no model reintroduces B1 | `> :watermark` in any sql/ file | unit | s2 | seen failing, passing |
```

The unproven row is a real result. Removing the conflict guard was expected to fail it, but the late row's `updated_at` is below the watermark, so the filter never reads it; with the watermark broken, `ROW_NUMBER` still picks the newer version. No single change makes the test fail, so it proves nothing yet. It stays in the catalog marked unproven until the s3 lookback re-reads older rows and the guard becomes the only defense.

Mutation for the suite, recorded under the table: `ORDER BY r.updated_at DESC` to `ASC` in the upsert; one test failed, restored, all pass. Captures:

```bash
sed -i 's/ORDER BY r.updated_at DESC/ORDER BY r.updated_at ASC/' sql/staging/stg_orders_upsert.sql
python3 -m pytest > results/s2/run/red.out 2>&1      # exit 1
git checkout -- sql/staging/stg_orders_upsert.sql
python3 -m pytest > results/s2/run/green.out 2>&1    # exit 0
```

`red.out` ends with:

```text
tests/test_load.py:38: AssertionError
1 failed, 5 passed in 0.03s
```

The failure is an assertion in the targeted test, which is what makes it proof. The standards check output goes to `results/s2/run/standards.out`; on this machine `sqlfluff` is not installed, so that one tool is reported as not run and the check stays open, not green.

## Section 3: review of code and tests

`results/s2/review.md`:

```markdown
# s2 review
Code (ponytail-review): B1 strict > watermark drops boundary rows - fixed in both staging models, rule test added.
Tests (ponytail-review): first failure-path test raised before any write, so removing the transaction left it
  green - rewritten with a trigger that fails the state write after the upsert.
Expectations: hand-derived literals from done.md; no test computes its expected value with load.py.
Missing behavior: empty raw_orders on first run - added to s3 follow-ups.
Standards check rerun after fixes: results/s2/run/standards.out (ruff, format, pyright, pytest pass; sqlfluff not run).
```

## Section 4: the results page is generated

`scripts/build_results.py` reads only captured files and escapes everything it embeds:

```python
def natural(path: Path) -> list[int | str]:
    """s10 sorts after s9, not before s2."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]


def section(sprint: Path) -> str:
    goal_file = sprint / "goal.md"
    goal = goal_file.read_text().strip() if goal_file.exists() else "(no goal.md)"
    parts = [f"<section id='{sprint.name}'><h2>{html.escape(sprint.name)}</h2>"]
    parts.append(f"<p>{html.escape(goal)}</p>")
    for png in sorted(sprint.glob("architecture*.png")):
        parts.append(f"<img src='{sprint.name}/{png.name}' alt='as-built {png.stem}'>")
    for out in sorted((sprint / "run").glob("*.out")):
        when = datetime.fromtimestamp(out.stat().st_mtime, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        parts.append(
            f"<h3>{html.escape(out.name)}</h3><p class='src'>source: {sprint.name}/run/{out.name},"
            f" captured {when}</p><pre>{html.escape(out.read_text())}</pre>"
        )
    return "\n".join(parts) + "</section>"


def main() -> int:
    sprints = sorted((p for p in RESULTS.iterdir() if p.is_dir()), key=natural, reverse=True)
    if not sprints:
        sys.exit("no results/<sprint>/ folders to build from")
    body = "\n".join(section(s) for s in sprints)
    page = f"<!doctype html><meta charset='utf-8'><title>Results</title>\n{body}\n"
    (RESULTS / "index.html").write_text(page)
    print(f"results/index.html: {len(sprints)} sprints, newest {sprints[0].name}")
    return 0
```

`make results` printed `results/index.html: 2 sprints, newest s2`; with an `s10` folder added it printed `newest s10`, which plain name sorting gets wrong. `html.escape` matters here: pytest output contains `<` and `>` (`assert [...] == [...]`), and unescaped it would vanish into the markup. This skeleton covers goal, as-built PNGs and verbatim terminal output with source and capture time; the before/after tables, metrics and commands come from further captured files the same way (the command for each `.out` is in `results/<sprint>/progress-table.md`, see `results-capture`). The page is then rendered to PNG and looked at.

## Section 5: captures

The s2 as-built diagram (`results/s2/arch.src.html` -> `architecture.html` -> `architecture.png` and `architecture-dark.png`) is built with the `results-capture` commands; this example does not repeat them.

Checked: ran every catalog mutation (ORDER BY flip, guard removed, watermark not advanced, `>` boundary, transaction removed, rule-test offender) and the red/green capture, `ruff check`, `ruff format --check`, `pyright` and pytest (6 passed) on a scratch copy; ran `build_results.py` with two sprints and with an added `s10`. `sqlfluff` was not available, so `sqlfluff lint sql/` was not run.
