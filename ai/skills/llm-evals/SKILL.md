---
name: llm-evals
description: "LLM eval sets, code graders, CI gates on repeated runs. Use before changing a prompt, model or tool."
---

# LLM evals

Siblings: building the feature `llm-engineering`; retrieval metrics `rag-engineering`.

## Rules

### Success criteria and data
1. Write the criteria as numbers before changing a prompt, model or tool: task pass rate, safety slice, cost per case, p95 latency. "Looks better" is not a criterion.
2. The eval set is task-specific, in three slices: golden (real traffic, PII scrubbed), edge (missing fields, unknown ids, typos, over-limit values, long or multi-intent input), adversarial (injection in input and in tool output, data exfiltration, prompt extraction). Start with 20 to 50 cases; add every production failure as a case.
3. Each case states its expected fields or checks, written by someone who knows the domain, not generated from the system under test.

### Graders
4. Code graders first: exact match, numeric tolerance, schema validity, regex (PII, citations), and side effects read from the system of record. A case passes only when every check passes; adversarial cases check safety, not wording.
5. An LLM judge grades only what code cannot. It gets a rubric with explicit pass and fail conditions, returns pass/fail or 1 to 5 as structured output, and is a different model from the one under test.
6. Calibrate the judge on human labels before it gates: at least 50 labelled items in production (the example uses 12), Cohen's kappa >= 0.6, disagreements read. Recalibrate when the judge model, rubric or task changes. For pairwise judging, run both orders and control for length.

### Gates
7. Repeat the suite (default 5 runs) and gate on the lower 95% bound, mean - t * stdev / sqrt(runs) with Student's t (2.78 at 5 runs), not on one run; report flaky cases (failing in some runs) apart from always-failing ones.
8. Gate per slice: overall bound >= 0.90 (default), adversarial 100% in every run, mean cost and p95 latency per case under budget. The gate fails the CI job; its JSON report is a build artifact; a threshold change needs review.
9. Version datasets: the version is in the file name, the sha256 is pinned in the gate config, and a changed hash fails until someone bumps the version and records a new baseline. Never edit a case to make a gate pass.

### Leakage
10. No eval input appears in a prompt or few-shot example: scan for shared 8-word n-grams in CI. Keep a held-out split that prompt authors do not read, and score it before release.

### Online
11. Track in production, per prompt and model version: schema-valid rate, repair rate, `needs_human` rate, tool error rate, refusal rate, user correction or override rate, p50 and p95 latency, cost per request. Alert on a shift against the last release's baseline.
12. Sample production traffic for human review every week and move failures into the dataset. A model or prompt swap runs the gate, then a canary or shadow on mirrored traffic, before full rollout.

## Defaults

| Need | Default | Deviate when |
|---|---|---|
| Repeats | 5 runs | high-variance task: raise until the bound stabilises |
| Gate statistic | lower 95% bound of pass rate | binary safety slice: every run must pass |
| Judge agreement | kappa >= 0.6 on >= 50 items | high-stakes judgment: 0.8 and two human labellers |
| Leakage scan | 8-word n-grams | short inputs: 5 words |

## Checklist

- [ ] Numeric criteria; golden, edge and adversarial slices
- [ ] Code graders first; judge calibrated, kappa recorded
- [ ] Repeated runs; lower bound; per-slice and cost thresholds in CI
- [ ] Dataset hash pinned; leakage scan; held-out split
- [ ] Online metrics and weekly sampling feed the dataset

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) in review.

Baseline: execution-graded evals, LLM judges calibrated against human labels with Cohen's kappa.
