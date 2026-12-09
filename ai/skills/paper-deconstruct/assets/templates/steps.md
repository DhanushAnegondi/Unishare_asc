# Steps: <paper title>

Budget: at most 20 steps (one BUILD per topic, one RUN where a topic needs a real run, one
CLOSE). Status values: todo, red (tests written and seen failing), green, done (run captured
and checked). Tier: Haiku, Sonnet, Opus.

| Step | Kind | Topic | Delivers | Paper source | Inputs (files, downloads with revision, earlier outputs) | Tests with hand-derived values | Pass condition (command -> result) | Depends on | Tier | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| S01 | BUILD | 01-<topic> | `src/<pkg>/<module>.py` | Sec. <n>, Eq. <n> | none | `tests/test_<x>.py`: <behavior> = <value worked by hand>; <behavior> = <value> | `make test` -> all pass | none | Sonnet | todo |
| S02 | RUN | 01-<topic> | `results/<sprint>/metrics/<x>.json`, `run/<x>.out` | Table <n> | <dataset @ revision, size>; S01 | dry run `--limit 2` checked first | `make run-<x>` -> metric within the tolerance of claim C<n>; needs <RAM, disk, minutes> | S01 | Sonnet | todo |
| S<n> | CLOSE | all | review, mutation check, results page, seal | - | all earlier outputs | mutation check: every mutant killed or explained | gate and `manifest.py verify` -> PASS | all | Sonnet | todo |

## Downloads

| What | Revision | Size | Used by | Deleted after |
|---|---|---|---|---|

## Claims covered

| Claim id (paper/claims.md) | Step that produces the evidence |
|---|---|

## Left out on purpose

| What (group by table or section) | Why | Cost if attempted | What is lost |
|---|---|---|---|
