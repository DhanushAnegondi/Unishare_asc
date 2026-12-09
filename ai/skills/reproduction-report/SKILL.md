---
name: reproduction-report
description: "Make a paper rebuild verifiable by a stranger: a tolerance fixed per claim before running, one verdict per claim from a closed list, a one-command rerun, a locked environment, a sha256 manifest of results and a REPRODUCTION.md that states exactly what was and was not reproduced. Use before any run whose result will be compared with the paper, and before reporting a paper as reproduced."
---

# Reproduction report

"Reproduced" is a claim about evidence. A reader who trusts nobody must be able to check it from
the repo alone: what the paper says, what was run, how close it came, and how to run it again.

Paths are relative to the paper folder.

## 1. Fix the bar before running (pre-registration)

In `paper/claims.md`, before the run that tests a claim, write for that claim:

- the paper value and where it is in the paper;
- the setup needed to test it (model, data, metric, shots, prompt format);
- the tolerance: the largest difference that still counts as agreement, and why (exact for
  arithmetic and shapes; a stated band for a benchmark, justified by sample size or seed spread);
- what kind of run will test it (same setup, scaled, quantized, Colab).

The tolerance is never changed after the number is seen. A change is a new row in
`docs/deviations.md` with the old value kept.

## 2. One verdict per claim, from this list only

| Verdict | Meaning | Allowed when |
|---|---|---|
| `reproduced` | Same quantity, paper's setup, inside the tolerance | The paper's model, data and metric were used; differences are listed and small |
| `reproduced at scale` | The mechanism or relation holds on a scaled-down model | The claim is about a mechanism or a ratio, not an absolute score |
| `partially reproduced` | Some of the claim's parts are inside tolerance, others not or not run | Each part is listed with its own number |
| `not reproduced` | It was run and the result is outside the tolerance | Reported as it is, with both numbers and the known differences |
| `not reproducible here` | It can not be run on the hardware available | The fit check that shows it is cited |
| `not reproducible` | Nobody outside the authors can run it: data, prompts, judge or recipe not released | The missing item is named |
| `not attempted` | Public materials would allow it, and this project chose not to run it | The reason and the cost are stated; never used to hide a result that was run |
| `cited` | Paper value shown for context, no attempt made | Always labeled cited |

Rules
- A scaled, quantized or subset number never earns `reproduced`. It earns `reproduced at scale`
  or `partially reproduced`, with the difference stated.
- The paper is "reproduced" only in the words of the summary table: N of M claims reproduced,
  and the rest by verdict. No headline says "paper reproduced" unless every claim is.
- A verdict without an evidence file is not a verdict.

## 3. Make it re-runnable

- `make reproduce` runs everything from a clean checkout: fetch, tests, runs, results, manifest.
  `make verify` runs the gate, the tests and the manifest check only.
- The environment is locked: `uv.lock` committed; Python, torch, CUDA and GPU model written into
  every metrics file and into `REPRODUCTION.md`.
- Every run records: git commit and dirty flag, command line, config, seed, dataset repo and
  revision, model repo, file and revision, device, start time, duration.
- Stochastic results are run with at least three seeds where the budget allows, and reported as
  mean and spread. A single-seed number is labeled single-seed and cannot be the only evidence
  for a comparison claim.
- Determinism is tested: the same seed gives the same metric twice (or the measured run-to-run
  difference is stated and is far below the tolerance).

## 4. Seal the results

After the last run and `make results`:

```
python scripts/manifest.py <paper_name> write      # from the research_papers root
python scripts/manifest.py <paper_name> verify
```

`results/MANIFEST.sha256` lists every captured file with its hash. A result file edited after
the run fails `verify`. The manifest is rewritten only by a new run, never by hand.

## 5. Write REPRODUCTION.md

From [the template](assets/templates/REPRODUCTION.md), generated where possible from
`paper/claims.md` and the metrics files. It is the first file a stranger opens. It holds: the
summary table of verdicts, how to rerun, the environment, each claim with paper value, our
value, tolerance, verdict and evidence file, every deviation, and what was not attempted.

## Done when

- [ ] Every claim has a tolerance written before its run, and one verdict from the list
- [ ] `make reproduce` and `make verify` exist and were run from a clean state
- [ ] `uv.lock` committed; environment recorded in metrics and in `REPRODUCTION.md`
- [ ] Manifest written and verified
- [ ] `fidelity-monitor` checked every verdict against its evidence file and returned PASS
- [ ] `python scripts/check_paper.py <paper_name>` passes
