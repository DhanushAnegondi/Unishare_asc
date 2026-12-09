---
name: debugging
description: "Find a bug's root cause: minimal repro, bisect, one refutable hypothesis at a time. Use when something fails or misbehaves."
---

# Debugging

The failure this prevents: shotgun edits. Each change made without a hypothesis hides the evidence for the next one, and a fix that "seems to work" is a coincidence until a test that failed before it passes after it.

## Rules

1. Reproduce first, with the smallest command that fails: one test (`pytest tests/x.py::test_y -x`), one CLI call, one query, one partition. Record the command, the exact output and the exit status. No repro, no fix: if it will not reproduce, collect the inputs, versions and environment of the failing run until it does.
2. Read the whole error: the first exception in the chain, not the last line; the full stack, including frames in libraries; warnings printed before it. Note the file and line where your code last ran.
3. Ask what changed: `git log -p --since=<when it last worked> -- <paths>`, lockfile and image diffs, config and data changes. When a good and a bad commit are known, bisect: `git bisect start <bad> <good>` then `git bisect run <repro command>` (exit 0 good, 125 skip, 1 to 127 otherwise bad).
4. Localize by halving: pick the midpoint of the path from input to wrong output, check the state there (log line, breakpoint, assertion at a boundary), and keep the half that is wrong. Boundaries first: function arguments and returns, process and network edges, table writes.
5. One hypothesis at a time, written down with the observation that would refute it, then the check. Refuted: write that down and move on. Never change two things at once.
6. Instrumentation is temporary and labelled (`# DEBUG(<ticket>)`); remove it before the fix is committed; `git diff` shows none.
7. Fix the root cause, not the symptom: no `try/except: pass`, no retry around a deterministic bug, no `distinct` to hide duplicates, no widened tolerance. Then search for every instance of the same class (`rg -n <pattern>`) and fix or list each.
8. Add a regression test that fails before the fix and passes after; run it both ways and keep both results for the PR.
9. Stop and report after three refuted hypotheses or about an hour without narrowing: what was ruled out, the current smallest repro, the next check.
10. The PR states cause, evidence, fix, regression test, other instances, and runs `blast-radius` and `verification-gate`.

## Variants

| Area | First checks |
|---|---|
| Data bug | Count rows at every stage to find the first wrong one; diff sample keys between expected and actual (`except` both ways); then grain, duplicate keys, nulls in join keys, time zones and date boundaries, late or replayed data |
| SQL | Run each CTE alone and count; check join cardinality (`count(*)` versus `count(distinct key)` each side); `EXPLAIN` (`EXPLAIN (ANALYZE, BUFFERS)` on Postgres, `EXPLAIN ANALYZE` on MySQL 8.0.18+) for estimate versus actual rows |
| Spark | `df.explain("formatted")` for the physical plan; Spark UI stage task-time spread for skew; schema drift (`df.printSchema()` against the expected schema); partition counts before and after shuffles |
| CI-only | Reproduce the CI environment: same image or runner OS, Python and tool versions from the log, env vars, locale and time zone, working directory and path separators, a clean checkout with no local caches |
| Flaky | Run the test 50 times (`pytest --count 50` with pytest-repeat, or a shell loop); random order with pytest-randomly, replaying a failure with `--randomly-seed=<n>`; look for time, ordering, shared state, network and concurrency |

Recipes and commands per variant: [playbooks](references/playbooks.md).

## Checklist

- [ ] Smallest failing command recorded with its output and exit status
- [ ] Whole error read; first failing frame in own code named
- [ ] Recent changes reviewed; bisected when a good commit exists
- [ ] Each hypothesis written with its refuting check and result
- [ ] Root cause stated; every instance of the class found
- [ ] Regression test seen failing before and passing after
- [ ] Debug instrumentation removed; blast radius and verification done

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
