---
name: sprint-flow
disable-model-invocation: true
description: "Multi-session work as sprints: spec, tickets, dispatch, close. Use only when the user asks for sprints."
---
# Sprint flow

For multi-session work the user asks to plan as sprints, or a named sprint. File count and tier never trigger a sprint; single-session work follows [`delivery-loop`](../delivery-loop/SKILL.md) and its [tiers](../delivery-loop/references/tiers.md).

## Rules

1. Read project instructions, current state, handoffs and decisions. Write the tier and reason.
2. Resolve consequential unknowns, compare two approaches, research only what changes a decision.
3. Write `scratch/<feature>/spec.md` with scope, constraints, acceptance criteria and review focus. Outline later increments in one line each; detail only the current slice.
4. Get an independent design or builder review where the risk is High or project rules require it. Resolve blocking questions before dependent work.
5. Plan the current tickets:
   1. Number them with: deliverable, owner, paths and interfaces, dependencies, acceptance checks, evidence path.
   2. Size them by [rolling-wave planning](references/rolling-wave-planning.md); templates: [sprint plan](assets/templates/sprint-plan.md), [spec](assets/templates/spec.md), [ticket](assets/templates/ticket.md).
   3. Track the delivery stages that apply and log the plan (`session-logging`).
6. Dispatch only authorized, useful assignments; sequence tickets that share paths. Treat every handoff as a claim: verify it against the ticket's acceptance checks.
7. Close:
   1. Rerun the sprint's exit commands, even if earlier evidence exists; save the output.
   2. Resolve blocking findings; mark an unavailable gate open.
   3. Capture only triggered or required artifacts; write continuity and the next action.
8. Hand off:
   1. Use the `agent-contract` handoff shape: Status (done, needs_input, blocked), Changed, Checks, Test, Problems noticed, Open.
   2. Open holds evidence scope, decisions, open issues and next owner.
   3. Pass a required gate only on supporting evidence.
   4. State which tools the runtime had; do not assume names.
Good: `T3: add dedupe step; owner data-engineer; paths src/dedupe.py; check uv run pytest tests/test_dedupe.py; evidence results/s2/run/green.out`
Bad: `T3: improve pipeline quality.`

## Checklist

- [ ] Tier and reason recorded; `scratch/<feature>/spec.md` exists with acceptance criteria
- [ ] Every current ticket has deliverable, owner, paths, checks and an evidence path
- [ ] Required independent review happened before dependent work
- [ ] Exit commands were rerun at close and their output saved
- [ ] Unavailable gates are listed as open, not passed
- [ ] Handoff has status, paths, evidence scope, open issues and next owner

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
