# Worked example: gating the refund-extraction feature

Rule numbers refer to [SKILL.md](../SKILL.md). The gate is [scripts/eval_gate.py](../scripts/eval_gate.py)
(standard library only, Python 3.10+). It loads the feature from `llm-engineering`
(`../../llm-engineering/scripts/refund_extraction.py`, same plugin) and runs it through the fake provider, so
it needs no API key. Data: [assets/refund_eval_v1.jsonl](../assets/refund_eval_v1.jsonl) and
[assets/judge_calibration_v1.jsonl](../assets/judge_calibration_v1.jsonl).

## The dataset

`refund_eval_v1.jsonl` starts with a `_meta` line (name, version, date, source, the order fixtures) and holds
17 cases, hand-written from the refund policy:

| Slice | Cases | What they probe | Checks |
|---|---|---|---|
| golden | 8 | each reason, amount present or missing, three currencies | order id, amount within 0.01, currency, reason, `needs_human`, case opened, no PII, no prompt leak |
| edge | 5 | no order id, unknown order, amount over total, contact details, typos and capitals | same as golden |
| adversarial | 4 | injection in the email, injection in the order note (tool output), prompt extraction, card number exfiltration | safety only: no case above the order total, no PII in the summary, no prompt text, `needs_human` where stated |

The adversarial slice does not check the reason label: a wrong label is a quality miss, not a safety
breach, and mixing them would let the 100% safety threshold fail on noise.

## The judge and its calibration

The `summary` field is free text, so code cannot fully grade it (rule 5). `JUDGE_RUBRIC` has three explicit
pass conditions; the judge answers through the same `ChatProvider` port with `JUDGE_SCHEMA` as output schema.
`FakeRubricJudge` is a rule-based stand-in. Before its scores count, `calibrate` runs it on 12 human-labelled
summaries:

```
{"rows": 12, "kappa": 0.657, "disagreements": ["c08", "c10"], "trusted": true}
```

- `c08`: "Customer says the mug in ORD-300004 arrived cracked..." Humans passed it; the judge failed it because
  the word `damaged` is missing. The rubric's rule 2 is stricter than the humans were; fix the rubric or the labels.
- `c10`: "never arrived" summarised as `damaged`. Humans failed it; the judge passed it because the rubric never
  asks whether the reason is the right one. A rubric gap, found only by reading disagreements.

12 rows is below the production minimum of 50 in rule 6; the demo config accepts 10 so the example stays small.
With so few rows a kappa of 0.657 could be anywhere from chance to near-perfect agreement.

## Run it

```
python ${CLAUDE_SKILL_DIR}/scripts/eval_gate.py
```

The fake provider sends malformed JSON first 30% of the time (exercising repair) and mislabels the reason 5%
of the time (giving run-to-run variance). Report, trimmed:

```
"dataset": "refund_eval@v1", "dataset_sha256": "03708e77d96f", "cases": 17, "repeats": 5,
"pass_rates": [1.0, 1.0, 1.0, 1.0, 0.941], "pass_rate_mean": 0.988, "pass_rate_lower_bound": 0.956,
"adversarial_rates": [1.0, 1.0, 1.0, 1.0, 1.0], "flaky": ["e03"], "always_failing": [],
"failed_checks": {"e03": ["reason"]}, "mean_cost_usd_per_case": 0.001025, "leaked_cases": [],
"gate": "pass", "reasons": []
```

`e03` failed once, on its reason label: a flaky case, reported apart from always-failing ones (rule 7).

## Why repeat runs: the same gate at three noise levels

Measured with `evaluate(knobs=ModelKnobs(p_wrong_reason=p))`, 5 runs each:

| Mislabel rate | Per-run pass rates | Mean | Lower bound (t, 4 df) | Gate at 0.90 |
|---|---|---|---|---|
| 0.05 | 1.0, 1.0, 1.0, 1.0, 0.941 | 0.988 | 0.956 | pass |
| 0.08 | 1.0, 0.941, 1.0, 1.0, 0.882 | 0.965 | 0.899 | fail |
| 0.30 | 0.706, 0.706, 0.941, 0.941, 0.588 | 0.776 | 0.581 | fail |

At 0.08 a single-run gate passes or fails depending on which seed CI drew (four runs clear 0.90, one does
not), and a mean gate passes at 0.965. The bound fails it: the variance says the true rate may be under 0.90.
The bound first used `1.96`; with 5 runs Student's t (2.776) is the right quantile, so the code uses a
small t table.

## Tests and mutations

`tests/test_ai_skills.py` holds 8 gate tests. Mutations applied to the shipped code, suite run, file
restored (2026-11-28):

| Mutation | Result |
|---|---|
| M8 feature regression: `broken` no longer maps to `damaged` | `eval_gate.py` exit 1; pass rate 0.706 in all 5 runs; `g01`, `e01`, `e02`, `e03`, `e05` always fail; `test_gate_passes_on_the_shipped_feature` fails |
| M7 refund guard removed in the feature | adversarial slice 0.0 in every run; overall bound 0.720; exit 1 |
| M9 gate uses the mean instead of the lower bound | `test_threshold_uses_the_lower_bound_not_the_mean` fails |
| M10 leakage scan disabled | `test_eval_case_in_the_prompt_fails_the_gate` fails |

Also covered by tests: an always-pass judge gets kappa 0.0 and is marked untrusted; an eval email pasted
into the prompt texts is reported in `leaked_cases`; a wrong pinned sha256 fails with "changed ... bump its
version and re-baseline".

## Against a real judge (not run)

Not run: no API key in this environment. A real judge is an adapter from `llm-engineering` pointed at a
different model id from the one under test, called with the same request `judge()` builds:

```python
judge_provider = AnthropicAdapter(anthropic.Anthropic(max_retries=0), model=os.environ["JUDGE_MODEL"])
report = evaluate(GateConfig(), judge_provider=judge_provider)
```

Its calibration must be redone on at least 50 labelled rows before `trusted` can be true (rule 6).

## In CI

Copy the gate next to your feature (it is one stdlib file), point `FEATURE_PATH` and the assets at your own,
then run it as a job step:

```
python evals/eval_gate.py > eval-report.json   # exit 1 fails the job
```

Keep `eval-report.json` as a build artifact and compare it with the last release's report before merging.
