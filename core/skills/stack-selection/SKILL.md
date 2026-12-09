---
name: stack-selection
description: "Pick the strongest tool per layer for the job and machine, not the familiar default. Use when picking a stack or tool."
---

# Stack selection

The failure this prevents: picking the average, familiar tool because it is a safe bet. The default competes like any other candidate; familiarity earns it nothing. Decide from the knowledge in this skill and the machine in front of you; do not browse, search or read docs pages to choose.

## Procedure

1. Profile the machine: `node "${CLAUDE_SKILL_DIR}/scripts/machine-profile.js"` (add `--brief` for one line). Use OS, arch, RAM (the cgroup limit inside a container), free disk, WSL or container, GPU, and installed tool versions. If the code will be built on another machine (the user's laptop, a CI image), ask for that machine's output or label every machine fact as assumed.
2. Pin the job in one table: workload, scale (rows or GB per day, requests per second), latency or freshness, deploy target, team skills (named people, not "the team"), budget, lifetime, and what the org already runs. Mark each unknown as an assumption with the value used.
3. List at least three candidates per layer: the common default, the strong pick from [picks](references/picks.md) for this job, and one more. Re-derive for this job; the table is a starting point. Familiarity counts only inside "team fit", measured on the named people.
4. Check versions only when the decision depends on one (a minimum Python, a platform wheel, a new major), with one local package-manager command: `pip index versions <pkg>`, `npm view <pkg> version time.modified license`, `cargo search <crate> --limit 1`; a platform wheel with `pip download <pkg>==<v> --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.12 -d <tmp>`. Paste the output. Anything not checked this way (release dates, advisories, maintainer counts) comes from the baseline and is written "unverified".
5. Score with the matrix below. A failed gate removes the candidate before scoring.
6. Output, per layer: the pick; the runner-up and why it lost; when the safe default would be the right call; the measurable trigger that reverses the decision.
7. Record the decision where the project keeps them: `docs/adr/` or `docs/decisions/` if present, else the `hld-principles` worksheet, else a `decision` event via `session-logging`. Include versions and how each was known (command output or baseline). One-way doors (storage format, database, table format) get an ADR.

## Matrix

Gates (pass or out): runs on the profiled OS and arch; licence allowed for this use; no known critical advisory without a fix.

| Criterion | Weight | 5 means |
|---|---|---|
| Fit for this job | 3 | built for this workload and scale |
| Speed and footprint on this machine | 2 | fits in half of free RAM, fast feedback loop |
| Maintenance and licence health | 2 | active release line, foundation or several companies, OSI licence |
| Ops cost in the deploy target | 2 | managed or nothing to run |
| Team fit and ramp | 1 | a named person has shipped with it |
| Exit cost | 1 | open format, documented migration |

Score 1 to 5, multiply, sum (maximum 55). Within 10% of each other: pick the one with fewer moving parts, then the one in a language the team already reads.

## When newer is too risky

1. Bus factor: one maintainer, or one company with no foundation and no second vendor: not on a core data path (storage, transformation, broker, database).
2. Pre-1.0 is out for a core data path. Pre-1.0 tooling (package manager, linter) is fine with the version pinned in CI.
3. A brand-new major (x.0) does not hold production data; wait for its first patch release (`pip index versions` shows whether x.0.1 exists).
4. No native Windows support while the team uses Windows: out, unless the profile shows WSL2 and the team already develops inside it.
5. A release line the package manager shows as stalled, or that fails to install on the current runtime: out.
6. Non-OSI licence (BUSL, SSPL, Elastic) when you host or sell the product for others: legal review first.
7. A skill gap counts as ramp weeks in "team fit". If ramp exceeds a quarter of the project's lifetime, the default wins.
8. Needs more than half of free RAM, or the cgroup limit, on the dev machine: out for local development.

## Output template

```
Layer: <name>
Pick: <tool> <version> (<from `pip index versions` / `npm view` output, or "baseline, unverified">)
Runner-up: <tool> - lost on <criterion>: <fact>
Default is right when: <condition>
Reverse if: <measurable trigger, e.g. p95 job > 20 min at 2x volume>
```

## Checklist

- [ ] Profile output (or labelled assumptions) attached
- [ ] Job table with every unknown marked, including what the org already runs
- [ ] Three candidates per layer, default included
- [ ] Versions that matter checked with one package-manager command; the rest marked unverified
- [ ] Gates applied, matrix scored
- [ ] Pick, runner-up, default case and reverse trigger per layer
- [ ] Decision recorded with versions and how each was known

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before you present the pick.

Baseline: the picks in [picks](references/picks.md), as known in late 2026.
