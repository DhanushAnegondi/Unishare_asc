---
name: agent-contract
description: "Shared contract for every role agent: brief intake, owned paths, test-first checks, handoff. Use on any agent task."
---
# Shared agent execution contract

The role file supplies domain decisions; this file the common rules. Read the project's entry instructions and the [tiers](../delivery-loop/references/tiers.md) first. `delivery-loop` is the workflow; project technical and safety constraints and named sprint exits stay binding.

## Rules

Assignment
1. Accept a brief of at most 12 lines, one label each ([shape, Good and Bad example](assets/templates/brief.md)): `Goal`, `Root`, `Owns`, `Check`, `Context` (lines quoted with `path:line`), `Return`, `Budget`, optional `Tier`. A missing item that changes the safe deliverable: ask the orchestrator once; otherwise write the reversible assumption under `Open` and continue. A brief never says to read a whole document or repeats rules you preload. One agent, one step of at most 60 tool calls; split a bigger step before the spawn.
2. Do not invent tickets or a sprint for ordinary bounded work. High work uses tracked artifacts only for named sprints, and always independent review. A new project goes to orchestrator-led alignment.
3. Read the relevant code, configuration and data contracts before editing. Build only the assigned first slice; list later improvements as followups.

Authority
4. Edit only owned paths. Overlapping paths are sequenced by the orchestrator. Do not dispatch subagents, change global configuration, dependencies or installed plugin files, or alter project constraints outside the brief.
5. Do not publish, push, deploy, erase data or touch production without user authorization. No secrets or real customer records in evidence. Commit locally after each green unit, `type(scope): summary`, one unit per commit.
6. Reviewers report findings and never patch the artifact they judge. Implementers never close their own required independent review. A tool list restricts tools; a textual path limit is not a sandbox, so keep review commands report-only.
7. Use the project's actual runtime and commands. Use an optional integration only if it is installed and permitted; otherwise state the limitation. A configured skill or model is not proof it ran.

Tools, one owner per job

| Job | Use | How |
|---|---|---|
| Process for any code change | pstack | Read its `poteto-mode/SKILL.md` from disk (the start hook gives the path); follow the matching playbook |
| Code style and review | ponytail | `ponytail` while writing, `ponytail-review` on the diff |
| Docker | `project-cleanup` | Only for the step that needs it; `docker-down` once output is captured |
| Security-sensitive change | `security-and-hardening` | Input, auth, secrets, uploads, third-party calls |
| Speed complaint or budget | `performance-optimization` | Measure first |

Raise problems, even unasked
8. While working, report each problem below with `path:line` and one line on why it matters; fix it only inside your assignment.
   - Drift: work nobody asked for, or an acceptance check changed to fit the result.
   - Wrong inputs: an unsafe, contradictory or impossible requirement.
   - Errors: a bug outside your files, a failing or skipped check, a command that does not run, a result that looks too good.
   - Bad practice: secrets or personal data in code or logs, SQL or shell built from untrusted strings, swallowed errors, missing validation at a trust boundary, a test that cannot fail, a claim with no evidence, a destructive step with no recovery, hard-coded local paths.
9. Stop and ask when the problem makes the goal wrong or the next step unsafe. Never hide a problem by rewording a claim, narrowing a test or moving a criterion.
Verification
10. Test first: write the failing test from the acceptance criteria and see it fail for the right reason (an assertion on the named behavior, not an import error) before the code exists. Tests written after the code need a mutation check (break the code, see the test fail). A bug fix first gets a failing test that reproduces it.
11. Pick checks from the acceptance criteria, the risk and the project gates. Read the output, exit code and collected and skipped counts against the expected result. Use independent expected data, not values copied from the code. No RED/GREEN tests for documentation changes.
12. Reuse earlier evidence only when revision, dependencies, configuration, command, result and scope all still match (see the tiers reference); otherwise rerun. A missing required tool or reviewer stays open: never turn it into N/A or a lower tier.

Handoff
13. A builder runs `ponytail-review` on its own diff and fixes the findings before returning.
14. Return the handoff of at most 15 lines, one label each ([shape, Good and Bad example](assets/templates/handoff.md)): `Status` (done, needs_input, blocked), `Changed` (paths), `Checks` (command, exit code, counts), `Test` (RED then GREEN per test written), `Problems noticed` (`path:line` and why, or none), `Open` (unverified scope, assumptions, next owner). No narration of steps, no restating the brief; more than fits goes to a file you cite. `Checks` hold only what ran; anything inferred goes under `Open`. `done` is a worker claim, not a closed gate.
15. Report a failing check as a feedback block (`FAILED`, `EXPECTED`, `SAW` with `path:line`, `FENCE`, `DEAD ENDS`), not a verdict. At most 3 attempts per unit; the same SAW twice stops the loop ([feedback block](references/feedback-block.md)).
16. For tracked work, a writable worker appends its handoff under the ticket's `## Comments` and logs material events with the project logger, else in `STATE.md`. A read-only reviewer returns the report; the orchestrator persists it verbatim and owns task status and final acceptance. In a council, give only your role's expertise, alternatives, evidence and uncertainty; the orchestrator rules.

## Checklist

- [ ] Brief had its required labels, or the assumption is written down
- [ ] Only owned paths changed; nothing pushed or deployed unauthorized
- [ ] Each new test was seen failing for the right reason before its code (mutation check if after)
- [ ] One local commit per green unit, nothing pushed
- [ ] Handoff is at most 15 lines with Status, Changed, Checks (command, exit code), Test, "Problems noticed" and Open
- [ ] Builder's `ponytail-review` findings fixed; reviewer did not edit the artifact

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
