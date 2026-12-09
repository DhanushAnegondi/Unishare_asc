# Tiers

Classify by impact, uncertainty and reversibility, never by file count. Write `Tier: <Low|Standard|High> - <reason>` in `done.md` or the task note before the first edit. Promote when a High trigger appears; never demote to dodge a check.

| Tier | Use when | Minimum process and evidence |
|---|---|---|
| Low | Localized, reversible documentation or mechanical correction with no semantic, behavior or control change | One focused check and a `ponytail-review` of the diff. No `done.md`, reviewers, tickets or image capture. |
| Standard | Ordinary feature or refactor with understood boundaries and no High trigger | The full cycle in [`delivery-loop`](../SKILL.md). One agent may finish bounded work. The design gate runs when the change adds or alters a table, partitioning, write path, storage format, engine or lineage. |
| High | Rewrites data, changes a schema or table layout, touches shared tables, has no rollback, crosses a privacy, security or deployment boundary, or has an unresolved consequential unknown | The full cycle plus an always-on design review, independent final review and the project's full, failure and recovery checks. Tracked tickets only for named sprints (`sprint-flow`). |

Price the tier by undo, not by model confidence: Low = one-click undo (docs, tests, one function), ships on green; Standard = cleanup undo (shared helpers, auth, schemas), green plus trace plus a second opinion; High = no undo (migrations, deletes, emails, money), a human signs. No score replaces that signature.

An unavailable reviewer or tool keeps its gate open: record the limit and continue only independent work. Never label a missing check N/A.

## Evidence validity

Evidence names the revision, command, environment, result and scope it covers. Reuse it only while those inputs are unchanged; rerun after a relevant change, when provenance is doubtful, or when an explicit exit gate demands a fresh run. A worker's summary or a green status alone proves nothing: read the output and connect it to the acceptance check. Keep failed attempts as history. Documentation changes need no fabricated RED/GREEN test.

Precedence: runtime limits and the user, then project standards (`project-standards`) and named sprint exits, then this loop, then role guidance.
