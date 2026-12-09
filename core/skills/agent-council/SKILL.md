---
name: agent-council
description: "Council on a contested or one-way-door design choice. Use for architecture disputes or conflicting reviews; not reversible choices."
---

# Agent council

Evidence rubrics and reversal pitfalls: [decision evidence](references/decision-evidence.md). Adapt the [decision record](assets/templates/decision.md) to the project before framing.

Agents cannot message each other: the lead keeps one shared file, briefs each panelist and appends each return, so panelists need no write tools.

## When

Run one when any holds: the choice is a one-way door; two options both fit the spec; an agent's hand-off contradicts an ADR or another agent; the user asks for options. Skip reversible choices with a clear skill default.

## Rules

1. Frame before fanning out. A council without a rubric is a vote on vibes.
2. Round 1 is blind: panelists run in parallel and never read each other.
3. Panel of 3 by default, from the [panel table](references/roster.md). One panelist argues the strongest case against the leading option.
4. Label every claim `measured`, `cited` (primary source) or `inferred`. Inferred claims lose ties.
5. No averaging; if positions diverge wildly, re-frame the question.
6. Missing evidence beats debate: run a small prototype or spike and decide on the result.

## Protocol

1. **Frame** (lead) `scratch/<feature>/council/NN-<topic>.md`:
   ```markdown
   # Council NN: <question>
   Status: open
   Context: <pointers to spec, ADRs, GLOSSARY.md, data>
   Constraints: <hard limits: SLA, budget, platform>
   Rubric: <3-6 criteria with weights, e.g. correctness 3, ops cost 2, reversibility 2>
   Panel: <agent>, <agent>, <agent> (devil's advocate: <agent>)
   ```
2. **Round 1** (parallel, one message): each panelist returns `## Position: <agent>` (lead appends): Recommendation, Options considered (2+), Score per rubric criterion, Risks, Strongest argument for a rejected option, Confidence.
3. **Round 2** (continue the same agents with SendMessage, parallel): each reads all positions and returns `## Rebuttal: <agent>` (lead appends): concessions, challenges with evidence, final vote.
4. **Decide** (lead): unanimous: accept. Split: score options on the rubric using only labelled evidence, pick, record dissent. Append `## Decision` (choice, why, dissent, what would change our mind) and set `Status: decided`.
5. **Record**: ADR at `docs/adr/NNNN-slug.md` when the decision is hard to reverse, surprising without context and a real trade-off. Otherwise the council file is the record. Log (if the project has `scripts/log.py`): `python3 scripts/log.py decision "<choice>" --task <council file> --refs docs/adr/NNNN-slug.md`.
6. **Propagate**: point spec and affected tickets to the decision.

## Reversal

When later evidence contradicts a decision: new council or direct lead call, ADR status `Superseded by NNNN`, log a `learning`: what we got wrong and the signal that showed it.

## Pairing

- Competing implementations worth building: user runs `/arena` on the council question.
- Adversarial review of a decided design: user runs `/interrogate`.
- Interface design choices: panelists apply Matt's `codebase-design` design-it-twice.

## Checklist

- [ ] Rubric with weights written before round 1
- [ ] Each position has 2+ options and labelled evidence
- [ ] Decision section names dissent and the reversal trigger
- [ ] ADR written if one-way door; decision logged; tickets updated

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
