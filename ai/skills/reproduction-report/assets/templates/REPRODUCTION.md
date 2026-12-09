# Reproduction report: <paper title>

- Paper: <authors, year, arXiv id> (`paper/<file>.pdf`, sha256 <hash>)
- Report generated: <date> from commit <hash>
- Results sealed: `results/MANIFEST.sha256` (<n> files)

## Summary

| Verdict | Claims |
|---|---|
| reproduced | <n> |
| reproduced at scale | <n> |
| partially reproduced | <n> |
| not reproduced | <n> |
| not reproducible here | <n> |
| not reproducible | <n> |
| not attempted | <n> |
| cited | <n> |

<Two or three sentences: what a reader can rely on, and what they cannot.>

## Check it yourself

```
make verify       # gate, tests, manifest: minutes, no GPU
make reproduce    # everything from a clean checkout: <time>, <hardware>
```

Open `results/index.html` for the interactive view.

## Environment

| Item | Value |
|---|---|
| OS, CPU, RAM, GPU | |
| Python, torch, CUDA | |
| Lock file | `uv.lock` |
| Seeds | |

## Claims

| Id | Claim | Paper value (source) | Setup here | Our value | Tolerance (set before run) | Verdict | Evidence file |
|---|---|---|---|---|---|---|---|

## Method check

| Component | Paper source | Code | Test that pins it |
|---|---|---|---|

## Deviations from the paper

| # | Paper | Here | Why | Effect on claims |
|---|---|---|---|---|

## Not attempted and why

| What | Why it cannot be run | What would be needed |
|---|---|---|
