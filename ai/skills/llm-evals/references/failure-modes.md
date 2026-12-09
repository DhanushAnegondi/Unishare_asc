# Failure modes: LLM evals

Rule numbers refer to [SKILL.md](../SKILL.md). Report fields are those `evaluate` returns in
[scripts/eval_gate.py](../scripts/eval_gate.py).

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Single-run gate | CI flips between pass and fail on the same commit | One sample of a stochastic system compared with a threshold | Repeat runs; gate on the lower bound (rule 7) | Re-run the job on an unchanged commit: `pass_rates` across runs spans the threshold |
| Mean hides variance | Gate passes, users see frequent misses on some inputs | Gate on the mean; flaky cases averaged away | Lower bound plus a `flaky` list in the report (rule 7) | `pass_rate_mean - pass_rate_lower_bound > 0.05`, or `flaky` non-empty for two releases |
| Safety averaged into quality | Injection case fails, overall score still passes | One threshold over all slices | Adversarial slice 100% in every run, checked separately (rule 8) | `min(adversarial_rates) < 1.0` with `gate == "pass"` is a gate bug |
| Uncalibrated judge | Judge scores rise while user complaints rise too | Judge never compared with humans; rubric rewards length or tone | Kappa >= 0.6 on >= 50 human labels before gating (rule 6) | `judge.kappa` missing or below 0.6 in the report; read `judge.disagreements` |
| Self-grading | Same model judges its own output and rates it higher | Judge model id equals the feature model id | Different model for the judge (rule 5) | Config check in CI: `JUDGE_MODEL != LLM_MODEL` |
| Position or length bias | Pairwise judge prefers answer A, or the longer one | Fixed order in pairwise prompts; no length control | Run both orders, count a win only when both agree; compare at similar length (rule 6) | Swap-order agreement rate below 0.9 on the calibration set |
| Test set leaks into prompt | Eval score jumps after a prompt edit, production does not move | An eval case pasted as a few-shot example | n-gram scan in CI; held-out split (rule 10) | `leaked_cases` non-empty; held-out pass rate more than 0.05 below the main set |
| Dataset edited silently | Scores change with no code change; old reports not comparable | Cases fixed or removed in place to turn a gate green | sha256 pinned; version in file name; re-baseline on change (rule 9) | Gate reason "dataset ... changed"; `git log -p assets/refund_eval_v1.jsonl` |
| Grader checks the wrong place | A duplicate side effect passes the eval | Grader reads the model's claim (`case_id`) instead of the system of record | Grade side effects from the store they land in (rule 4) | Mutation: remove the idempotency check; the eval must fail |
| Eval set drifts from traffic | Gate green, online correction rate climbs | Cases written once, never refreshed from production | Weekly sample review; every incident becomes a case (rules 2, 12) | Online `needs_human` or correction rate 2x the eval's rate for the same slice |
| Cost regression unseen | Same accuracy, invoice up 3x after a prompt change | No cost threshold; cache-busting prompt edit | `max_mean_cost_usd` per case in the gate (rule 8) | `mean_cost_usd_per_case` vs the last release's report; prefix hash change in `llm_calls` |
