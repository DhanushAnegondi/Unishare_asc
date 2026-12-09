# Worked example: sprint s3 of the orders pipeline, intake to close

The user names a sprint: "s3: late data and customers. Exit: `make check`, `make test-integration`, `make results`." A named sprint with explicit exits is tracked work regardless of size. Its first ticket is the High composite-watermark change from the `delivery-loop` tiers (a schema change is High).

## Intake decisions

| Step | Decision |
|---|---|
| 1 Read state | `STATE.md` (s2 closed, follow-ups L1, L2), `lessons.md` L3, s2 `review.md`. Tier: High - checkpoint format change in 01; named sprint exits. |
| 2 Plan | One open decision: lookback window length. Reversible, so recorded as an assumption (48 h, configurable), not asked. |
| 3 Spec | `scratch/s3-late-data/spec.md`: current slice detailed, Postgres target outlined only. |
| 4 Design check | Independent `data-architect` review of the spec before 01 starts, because 01 changes stored state. Finding: lookback must reuse the composite watermark, not a second state row. Accepted; 03 now depends on 01. |
| 5 Tickets | "Implement late data" is too broad: no single worker can demonstrate it. Split into 01 (state format) and 03 (lookback reprocessing), each ending in an observable check. |
| 6 Dispatch | Ownership and order checked by a script before dispatch (below). 02 and 03 run in parallel after 01. |

## Produced artifact: the sprint plan

From the [sprint plan template](../assets/templates/sprint-plan.md):

```markdown
# Current sprint: s3 late data and customers
Tier and reason: High - pipeline_state format change (01); named sprint with explicit exits
Project / goal / first demonstration: orders-pipeline / rows arriving up to 48 h late are loaded exactly once,
  and stg_customers loads with the same contract / demo: replay a seeded late batch, stg row counts match the oracle
Spec and design decisions: scratch/s3-late-data/spec.md; data-architect review 2026-11-28 (lookback reuses 01 state)
## Current tickets
| Ticket | Outcome | Owner | Depends on | Owned paths | Exact acceptance check |
|---|---|---|---|---|---|
| 01 | composite watermark, migration 002 forward/down | db-developer | none | sql/schema/002_*.sql, src/orders_pipeline/load.py, tests/test_load.py | make check && python3 scripts/check_migration.py . |
| 02 | stg_customers incremental model | sql-agent | 01 | sql/staging/stg_customers_upsert.sql, tests/test_customers.py | pytest tests/test_customers.py -q |
| 03 | 48 h lookback reprocessing | etl-developer | 01 | src/orders_pipeline/lookback.py, tests/test_lookback.py | pytest tests/test_lookback.py -q; make test-integration |
| 04 | s3 section on the results page | results-capturer | 02, 03 | scripts/build_results.py, results/s3/** | make results; open results/index.html PNG |
## Gates and handoffs
Design check done (data-architect). Independent final review: data-reviewer on 01 and 03. Exit commands rerun at close.
Evidence under results/s3/run/. Capability gap: Docker on the build host is needed for make test-integration.
## Later waves
s4 Postgres target: outcome only - same contract tests pass against Postgres 16.
## Replan triggers
Lookback needs a second state row (breaks the design check ruling); raw_orders turns out not to be append-only;
integration run on Postgres disagrees with SQLite on row-value ordering.
```

## Ownership and order check before dispatch

Parallel tickets must not own the same paths; sequenced tickets may. `scripts/check_tickets.py` (stdlib `graphlib`, Python 3.9+):

```python
graph = {t: set(v["after"]) for t, v in TICKETS.items()}
try:
    print("order:", " -> ".join(TopologicalSorter(graph).static_order()))
except CycleError as err:
    sys.exit(f"dependency cycle: {' -> '.join(err.args[1])}")
problems = []
for x, y in combinations(TICKETS, 2):
    if ordered(x, y, graph):
        continue  # sequenced, so sharing a path is allowed
    for a in TICKETS[x]["owns"]:
        for b in TICKETS[y]["owns"]:
            if overlaps(a, b):
                problems.append(f"{x} and {y} can run in parallel but both own {a} / {b}")
print("\n".join(problems) or "no overlaps between parallel tickets")
sys.exit(1 if problems else 0)
```

`TICKETS` mirrors the table's Owned paths and Depends on columns; `overlaps` is `fnmatch` in both directions, and `ordered` follows `after` edges transitively. Output for the plan above:

```text
order: 01 -> 02 -> 03 -> 04
no overlaps between parallel tickets
```

With 03 also listing `tests/test_customers.py`: `02 and 03 can run in parallel but both own tests/test_customers.py / tests/test_customers.py`, exit 1. With 01 made to depend on 04: `dependency cycle: 01 -> 02 -> 04 -> 01`, exit 1. `fnmatch` comparison of two globs is a heuristic; a pair it misses still shows up as a merge conflict, so the orchestrator also compares the handoffs' Changed paths.

## Close

Earlier green runs from the builders do not count for the exit. At close, on the merged state:

```text
$ make check            -> exit 0 (ruff, format, pyright, 41 passed)
$ make test-integration -> exit 2: Cannot connect to the Docker daemon
$ make results          -> exit 0, results/index.html rebuilt
```

The integration exit is unavailable, not N/A. The sprint report:

```markdown
Status: done
Changed: tickets 01-04 merged; see ticket Comments for per-ticket paths
Evidence: make check and make results rerun at close (results/s3/run/close-check.out, close-results.out)
Open: exit `make test-integration` not run - Docker unavailable on the build host; gate stays open;
  03's lookback has no integration evidence. data-reviewer closed 01; 03 review waits on the integration run.
Decisions: lookback reuses composite watermark (data-architect ruling)
Next: orchestrator - start Docker, run make test-integration, then docker-down (project-cleanup); data-reviewer on 03
```

The sprint is not reported complete: one named exit has no passing run.

Checked: ran `check_tickets.py` (clean plan, overlap case, cycle case) with Python 3.13.18; `ruff check`, `ruff format --check` at line length 100 and `pyright` on it. The close outputs and the sprint plan are illustrative, not executed.
