---
name: blast-radius
description: "Write the PR's Blast radius section: what a change touches, who depends on it, what data it rewrites, how to undo it. Use before any PR, merge, migration or data rewrite."
---

# Blast radius

Required before a PR is opened or merged in any repo, and before any migration, backfill or data rewrite. A reviewer reads the section and knows what can break, for whom, and how it is undone. "Small change" is a conclusion of this skill, never a reason to skip it.

## Rules

1. Draft from the diff, not from memory: `python3 "${CLAUDE_SKILL_DIR}/scripts/blast_radius.py" <base>` (default base `origin/main`; `--repo <path>` from elsewhere). It lists changed files by surface, the changed top-level Python symbols, the SQL tables the changed statements write and read, and every tracked file that references them. It is a text search: every hit and every miss gets confirmed.
2. Enumerate every changed surface from `git diff --name-only <base>...HEAD`: files; public functions, classes and CLI commands; schemas, migrations and DDL; config, env vars and feature flags; scheduled jobs (DAGs, cron, workflow `schedule:`); tables and partitions written.
3. Find dependents per surface with the recipes in [finding dependents](references/finding-dependents.md): callers and imports (`rg -n -w <symbol>`), table and column names across SQL, dbt `ref()` and `source()`, DAGs and jobs, consumers named in the repo (exposures, dashboards, export jobs, API clients), CI and deploy configs. Follow one hop further for each dependent that is itself an entry point.
4. A removed or renamed symbol, column, table, env var or CLI flag with a remaining reference is a breaking change. Fix every reference in the same PR or keep the old name as a deprecated alias for one release.
5. Data impact names the rows or partitions rewritten (table, key range, dates), whether the write is reversible (append, idempotent overwrite of a partition, or destructive), and the backfill it needs, with its size and duration estimated from a row count, not a guess.
6. Rollback is concrete: the revert commit, the down migration or restore step (snapshot or time-travel id, retention checked), the feature flag, and the deploy order when code and schema must move in sequence (expand, migrate, contract). No rollback path makes the risk High and needs the owner's named approval.
7. Risk is Low, Medium or High with the reason in one line. High: a migration, a destructive statement, a removed name still referenced, a write to a table other teams read, or no rollback. Medium: a write, a config or CI or schedule change, or dependents outside the diff. Low: none of these. The script suggests a level; you own the final call.
8. Unknowns stay visible: consumers outside the repo, dynamic imports, string-built table names. Write "unknown: <what, who can confirm>" instead of dropping the line.
9. Re-run the draft after each push that changes the diff; a section written for an earlier diff is stale.

## Output (paste into the PR body)

```
## Blast radius
Touches: <surfaces and paths>
Depends on it: <files, jobs, tables, consumers; "unknown: ..." where unconfirmed>
Data impact: <rows/partitions rewritten; reversible or not; backfill size>
Risk: <Low|Medium|High> - <one-line reason>
Rollback: <revert / down migration or restore id / flag / deploy order>
Verified by: <commands run and results, from verification-gate>
```

## Checklist

- [ ] Script draft generated against the PR's real base; each hit confirmed, each miss explained
- [ ] Every surface in rule 2 listed or marked none
- [ ] Removed or renamed names: zero remaining references, or an alias kept
- [ ] Data impact names tables, ranges and reversibility; backfill sized from counts
- [ ] Rollback command or restore step written and possible within retention
- [ ] Risk level with its reason; unknowns named with an owner
- [ ] Verified by points at real evidence

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
