---
name: delivery-loop
description: "Test-first build cycle: contract, design gate with cost model, RED and GREEN per unit, one parallel review, commit per unit. Use for any Standard or High code or data build."
---

# Delivery loop

Follows pstack's Feature playbook; read each named pstack leaf skill (`../<name>/SKILL.md` beside `poteto-mode`) at its step.

## Rules

[Tiers](references/tiers.md): Low needs one focused check and `ponytail-review`. Standard and High run steps 0-6.

0. **Align.**
   1. New project (no source files, no `STATE.md`): the lead asks the human the fewest questions that decide the build, in one message, each with the default taken if unanswered: who uses it and for what; the data, its shape and volume; what done looks like as a passing command; constraints; out of scope.
   2. Write the answers, or with nobody to answer (headless) the defaults taken, to `STATE.md` under Assumptions and in your reply. Then build.
   3. This is the only planned stop; after it never block on the human on reversible work.
   4. Existing codebase: before any edit Read the entry instructions, find the test command, Read the code the task touches. Use its style and test runner. Reproduce a bug as a failing test first.
   5. Write [`done.md`](assets/templates/done.md) before the first edit. Each `done_when` check must fail on the current code, else the agent solves an easier task. `pipeline-tester` or the lead writes the acceptance suite from it; builders never edit it.
1. **Data shape first** (`principle-foundational-thinking`). Before logic, fix grain, keys, partitions, unit of write and unit of retry.
2. **Design gate**, when the change adds or alters a table, partitioning, write path, storage format, engine or lineage.
   1. Spawn `data-architect`: `design.md` with the two best alternatives and a cost model at 1x, 10x and 100x volume.
   2. `data-reviewer` reviews it (High always; Standard when data is rewritten). Fix blocking findings before code.
   3. Open reversible fork (no past `decision` lesson): prototype the two best in `scratch/` (`poteto-mode/playbooks/prototype.md`), measure, keep the winner, `add decision` (`principle-never-block-on-the-human`).
3. **Units, test first** (`principle-sequence-verifiable-units`, `tdd`). One unit = one behavior, about 30 minutes, at most 3 files.
   1. Unit 1 of a project is the fast check: one command for lint, types and unit tests in about a minute (UI: plus a screenshot script); later units reuse it.
   2. Write the failing test from `done.md`. Run it; it must fail on the named behavior, not an import error (RED, output saved).
   3. Write the smallest code that passes (GREEN). Refactor. Run the fast check. Look at the artifact.
   4. Commit locally, one unit per commit, `type(scope): summary`; update `STATE.md`.
   5. Freeze a unit that passed its gate, and the acceptance suite; a failure reruns only that unit.
   6. Order B after A only if B breaks when it starts first; else run in parallel.
   7. Tests written after code need a mutation check.
   8. A failing check goes to a fresh worker; at most 3 attempts per unit; the same SAW twice stops the loop (`agent-contract`); dead ends go to `never` in `STATE.md`.
   9. Deterministic steps (merge, sort, dedupe, count, format) are scripts, not agents.
   10. Write each brief in the `agent-contract` brief shape ([template](../agent-contract/assets/templates/brief.md)); a hook flags a brief that breaks it.
4. **Measure** (`principle-explain-the-number`, `benchmark-checklist`). Measure every cost-model or performance number on the built code; a gap over 2x from the prediction is a finding.
5. **One review round, in parallel.**
   1. The builder runs `ponytail-review` on its own diff, then pstack `no-comments`.
   2. Spawn `code-reviewer` and `data-reviewer`; High adds one adversary per risk area (`interrogate`).
   3. A reviewer blocks only on the `done.md` list or a bug with a concrete failing case; the rest is `later`.
   4. Fix the class: name the pattern, search every instance, fix all, add a check.
   5. Re-review only the fix diff; at most 2 rounds, then tell the user.
6. **Close** (`principle-prove-it-works`). Run the real artifact end to end. The README states guarantees, limits and a runnable example with real output; list where the code differs from the design. A finding class seen twice goes to `lessons.md`. An unattended or long run ends with `show-me-your-work`.

**Goal check.** After each unit and before closing, reread the `done.md` goal against what was built. If passing checks no longer serve it, stop and say what drifted. Change the goal or a criterion only with the user's agreement, recorded in `done.md`.

## Checklist

- [ ] `done.md` existed before the first edit; new project: answers in `STATE.md`; existing: code read first
- [ ] Every unit's test was seen failing for the right reason before its code existed
- [ ] `STATE.md` names the exact `next:` step

Evidence: [stage evidence](references/stage-evidence.md); tracked High work: [gate ledger](assets/templates/gate-ledger.md).

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.