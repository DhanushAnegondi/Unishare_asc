---
name: software-testing
description: "Test order and layers for app code, SQL, Spark, pipelines: fakes, contracts, properties, mutation. Use when writing or reviewing tests."
---

# Software testing

The `test-engineer` agent preloads this skill. Everything needed is below or in `references/`; do not look up tool docs during normal work. Baseline: pytest 9, Hypothesis 6, Testcontainers 4, mutmut 3, Vitest 5, Playwright 1.6x, StrykerJS 10. Evidence for "done" is `verification-gate`; seams come from `lld-principles`; data checks (idempotency, backfill, diffs) from `pipeline-testing`.

## Order: draft first, then tests

1. Write a working version and run it once on real or recorded input before writing tests. Tests then pin behaviour that exists; tests written against an imagined design pin the imagination.
2. Then add layers in this order, each one green before the next. Every new test is seen failing against a deliberate break (flip an operator, drop a filter, remove a guard) before it counts.

| Layer | Proves | Runs on | Budget |
|---|---|---|---|
| Unit | Logic of one unit through its public seam | Python and fakes of your ports; no network, disk or clock | ms each |
| Smoke | The built artifact starts and does one trivial thing end to end | The real entry point (`uv run <cli> --help`, `GET /health`, one tiny job run) | seconds, every deploy |
| Integration | Adapters agree with the real dependency: SQL, types, transactions, time zones | The production engine in a container, image pinned | seconds each |

| Code | Unit | Smoke | Integration |
|---|---|---|---|
| App service | Domain logic through the service with fake ports | Process boots, health route, one request | Each adapter's contract suite on Postgres, MySQL, Redis or Kafka |
| SQL | Hand-derived rows through the query on a seeded schema in the production engine (no stand-in exists for SQL) | Migrations apply to an empty database; each view selects | Constraints, upserts, locking and isolation on the pinned engine |
| Spark | Pure transforms on a `local[2]` session, sorted-row equality, plan assertions | `main` runs on a one-day sample into `tmp_path` | Table format writes and JDBC to pinned Postgres or MySQL |
| Pipeline | Each task's pure step | The DAG imports and one interval runs on a tiny fixture | Rerun of an interval is idempotent on the real sink |

## Rules

3. Shape the suite by risk, not by a ratio. List the failures that cost most (money, data loss, a leak, a broken signup) and pin each with the cheapest test at the lowest layer that catches it.
4. Unit tests enter at seams: a public function, or a service built with its ports. Never test private helpers. Assert whole outcomes (the full value object), not calls, unless the call is the behaviour.
5. Fakes over mocks. A fake is a small working implementation of your port (dict-backed store, fixed clock). Never mock a type you do not own: wrap it in an adapter, fake the adapter.
6. One contract suite per port, parameterized over every adapter, the fake included. A fake without it drifts and the unit tests built on it lie.
7. Integration tests use the production engine: CI service containers or Testcontainers with the production version pinned (`postgres:17.2`, `mysql:8.4.3`, never `latest`). No mocked database, and no SQLite, DuckDB or H2 standing in for Postgres or MySQL. SQLite only where SQLite is the production store. A missing service fails the run; it never skips.
8. Property tests for invariants (totals, parsers, serializers, permutations) with Hypothesis or fast-check, each with one example test beside it: "order does not matter" also holds for wrong arithmetic.
9. End-to-end with Playwright for 3-10 revenue or signup journeys only: `getByRole` locators, web-first `expect`, sign-in state from a setup project, data created per test.
10. Mutation testing on changed domain modules (mutmut 3, StrykerJS `incremental: true`). Every survivor gets a test or a recorded equivalence reason. Gate domain modules at 80; do not gate glue.
11. Coverage is a floor: 80% line and branch on new code. A test without an assertion that can fail is deleted.
12. Flaky: fails then passes with no code change. Quarantine within 1 day with owner and ticket; fix or delete within 14. Retries label flakes; they never turn a gate green.
13. One builder per domain type (`a_discount(**overrides)`), valid by default; a test sets only the fields it is about. No shared mutable fixtures; suites pass in random order (`pytest-randomly`, Vitest `sequence.shuffle`).
14. Snapshots only for stable, reviewed output (CLI help, a published schema), updated in their own commit; never for timestamps, ids or large DOM trees.

## Defaults

| Need | Default | Deviate when |
|---|---|---|
| Python runner | pytest 9, `[tool.pytest]` with `strict = true` | stdlib-only script: `unittest` |
| TypeScript runner | Vitest 5 | Jest already in place and working |
| Test double | Fake of your own port | One-off outcome at a third-party edge: stub |
| Real dependency | CI service container, pinned tag | Local runs or no CI services: Testcontainers, same tag |
| Mutation | Changed files per PR, full run nightly | Module under 50 lines with exhaustive examples |
| Property runs | 200 examples, derandomized in CI | Slow property: 50 |

Config keys and commands: [tool notes](references/tool-notes.md).

## Checklist

- [ ] A working draft ran before the first test; then unit, smoke, integration, in that order
- [ ] Every new test seen failing against a deliberate break
- [ ] Top risks listed, each pinned at the lowest layer that catches it
- [ ] Fakes pass the same contract suite as the real adapters
- [ ] Integration on the production engine, image pinned; no mock, SQLite or DuckDB stand-in
- [ ] Mutation survivors killed or recorded; coverage at least 80% on new code
- [ ] No flaky test without owner, ticket and date; suite passes in random order

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
