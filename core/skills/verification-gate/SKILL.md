---
name: verification-gate
description: "Evidence that proves each claim before it is reported, with per-area minimums. Use before completion claims, handoffs, commits or PRs."
---

# Verification gate

Per the `delivery-loop` tiers reference, evidence validity depends on revision/digests, dependencies, environment, command, time, result and scope, not on the conversation turn. The gate runs on the finished unit, end to end: a unit-level test that passes proves little about the whole.

## Before claiming

1. State the precise claim and its acceptance criterion; choose checks that can establish it and satisfy explicit project gates.
2. Inspect the actual diff and connected behavior (`blast-radius` lists what it touches); select checks by tier and risk (a local typo needs no full suite).
3. Run missing or invalidated checks, using the project's own entry points (`make test`, `uv run pytest`, `npm test`, its CI job names) so local evidence matches the gate. Reuse trustworthy evidence only while relevant inputs, dependencies and environment are unchanged.
4. Read command output, exit status, collection and skips, and covered scope. Distinguish N/A with a reason from failed or unavailable.
5. Tie the reported outcome to the evidence and disclose limits. A worker summary, passing attestation parser or syntax check alone does not prove behavior or independent review.
5a. Evidence ladder, strongest first: deterministic (exit 0, schema validates), observable (the trace shows it ran), independent (a reviewer in a separate context), self-report ("looks good", "should pass"). A claim is only as strong as the weakest proof it accepts; self-report alone is unproven.
6. Every gate must be seen failing once: break the change on purpose (a mutant, a bad row, a dropped constraint) and confirm the check goes red, then restore.

## Per-area minimum

Details, commands and dialect notes: [area checks](references/area-checks.md).

| Area | Minimum evidence before "works" |
|---|---|
| Code | Lint and format check; type check; unit tests with collected count; smoke run of the real entry point (CLI `--help` plus one real call, app start plus one request) |
| SQL | Runs on the target dialect (Postgres or MySQL, never a stand-in engine); constraints hold; each DQ assertion query returns zero rows; `EXPLAIN` on large tables; rerun is idempotent |
| Spark | Local run on a fixture; `explain("formatted")` checked for skew, unexpected shuffles and broadcast size; output partition count and row counts; rerun gives identical output |
| Pipelines | Input and output contract checked; source-to-target reconciliation for a bounded interval; idempotent rerun; one failure drill (kill mid-run, rerun, reconcile) |
| CI | The gate fails on a deliberately broken change; the workflow ran on the target branch or PR with the required checks reporting |

## Proof boundaries

| Claim | Evidence needed |
|---|---|
| Tests pass | Intended scope collected; results and exit status; no concealed failures |
| Bug corrected | Reproduced failure, passing fix, regression test seen failing before the fix |
| Pipeline works | Input/output contract and reconciliation for a bounded interval |
| Idempotent | Same interval rerun, outputs compared, no unexplained differences |
| Migration safe | Apply and rollback on representative state on the target engine, limits recorded |
| Deployed | Target and artifact identity, smoke and health evidence |
| Requirements met | Each applicable acceptance criterion mapped to evidence |
| Required independent review passed | Reviewer's scope, findings and required reruns |

Full suites run when project exit gates or changed behavior/risk require them, not after each message. Keep unrelated failures visible with evidence. High work cannot close with a missing reviewer.

## Checklist

- [ ] Each claim has a criterion, an exact command and its observed exit and counts
- [ ] Area minimum met, or the gap written as unproven (not N/A)
- [ ] Each gate seen failing once on a deliberate break
- [ ] Engine, dialect, target and dataset recorded for every data claim
- [ ] Report narrowed to what the evidence proves

Pitfalls: [claim evidence](references/claim-evidence.md); evidence map: [claim ledger](assets/templates/claim-ledger.md).

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
