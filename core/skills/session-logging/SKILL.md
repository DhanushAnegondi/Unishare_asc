---
name: session-logging
description: "Record plans, decisions and lessons where the next session finds them: STATE.md first. Use at stage ends and after meaningful events."
---
# Session logging

Records are proportional ([tiers](../delivery-loop/references/tiers.md)): Low uses one outcome event with tier, reason and check; Standard a short plan and result; High keeps tracked decisions, gates and handoffs.

## Rules

1. Rewrite `STATE.md` (`ledger/STATE.md` with a ledger) in place at every stage end, while the session is sharp; it is the only resume file. Sections: Status with `next:` (step, file:line), Tests, Findings, Waiting on the user, U-turns, Dead ends. 8 KB max: a hook injects it at start and after compaction (hook text is cut at 10,000 characters). History goes to the logs; old handoffs are never reread. At 300K context a hook nudges (rewrite now, hand off at the next stage end), at 360K it warns (finish the step, hand off); compaction fires at 400K. A subagent is told at 50 and at 60 calls of its 60-call step budget: finish and report, or return `needs_input` with what is left. On resume of a session at 150K tokens or more the hook says it is re-sent uncached: start a fresh session from `STATE.md`.
2. Append events to `logs/events.jsonl` only with `scripts/log.py`; never hand-edit the stream. Progress and durable lessons go to `logs/PROGRESS.md` and `logs/LEARNINGS.md` through the logger.
3. Put narrative continuity in `logs/sessions/` when High or sprint work requires it. Put delegated handoffs and review findings under the ticket's `## Comments`. Put consequential decisions in an ADR or council record, not routine corrections.
4. Core hooks write no log entries (they inject `STATE.md`; Stop blocks code changes that left it stale). Log manually and never claim automation ran.
5. Log with `python3 scripts/log.py <type> "<message>" --agent <actual-role> --task <project/path>`. Types: `plan`, `decision`, `progress`, `success`, `failure`, `error`, `learning`, `handoff`, `ruling`. A `gate` event adds `stage` and `verdict` per the logger interface. Without `scripts/log.py`, append the same facts to `logs/PROGRESS.md` and `logs/LEARNINGS.md` by hand.
6. Keep each message to one line; point to the evidence path, do not copy it.
7. Log a meaningful failure before retrying, then its resolution. Log a `learning` only when it changes a future decision; routine work needs none.
8. Never log secrets, tokens, credentials or row-level PII; redaction is a backstop.
9. Use the [session journal](assets/templates/session-journal.md) only when the work needs a resume record. Pitfalls: [journal hygiene](references/journal-hygiene.md).

Good: `log.py failure "dbt test unique_orders_id failed, 3 dupes; see results/s2/run/red.out" --agent data-engineer --task shop/etl`
Bad: `log.py progress "worked on stuff"`

## Checklist

- [ ] `STATE.md` was rewritten in place at this stage end, under 8 KB, with the `next:` step
- [ ] Every event came from `scripts/log.py` (or the manual fallback), with an actual role name
- [ ] Failures are logged before the retry and again with their resolution
- [ ] Each entry points to evidence instead of pasting it
- [ ] No secret, token or row-level PII appears in any log
- [ ] Log depth matches the tier

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
