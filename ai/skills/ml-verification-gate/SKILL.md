---
name: ml-verification-gate
description: "Validate evidence provenance and scope before reporting an outcome, a metric or closing a gate. Use before completion claims, handoffs, commits, PRs and README numbers."
---

# Verification gate

Evidence validity follows [workflow policy](../apiv-method/references/workflow-policy.md): revision, dependencies, environment, command, time, result and scope. It does not depend on the conversation turn.

## Before claiming an outcome

1. State the precise claim and the acceptance criterion it satisfies.
2. Inspect the actual artifact (diff, output file, trace), not a worker summary.
3. Run missing or invalidated checks. Reuse evidence only when relevant inputs, dependencies and environment are unchanged.
4. Read command output, exit status, collected/skipped counts and covered scope. N/A needs a reason; unavailable or failed is not N/A.
5. Tie the claim to the evidence and disclose limits.

## Proof boundaries

| Claim | Evidence needed |
|---|---|
| Tests pass | Intended scope collected; exit status 0; no hidden skips. |
| Bug fixed | Reproduced failure, then passing regression test. |
| Metric improved (validation loss, bits per character, accuracy, F1) | Both systems evaluated on the same held-out split; result file path, model config, seed, device and corpus hash recorded. |
| Reproducible run | Same seed, config and device class gives the same metric within the stated tolerance; the tolerance and both runs are recorded. |
| Model learned | Validation metric beats a stated baseline (n-gram, majority class) on the same split, with the margin and the sample size shown. |
| Handles bad input | Bad request sent, handler returned a clear 4xx, server kept serving. |
| Independent review passed | A separate reviewer returned `VERDICT: PASS` on the actual diff. |

No number goes into a README or RESULTS.md without a recorded run. Planned, executed, inferred and measured stay labelled apart.

Read [claim evidence](references/claim-evidence.md) for pitfalls. Use the [claim ledger](assets/templates/claim-ledger.md) when a tracked evidence map helps.
