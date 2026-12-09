---
name: paper-deconstruct
description: "Break a research paper into a short brief, the claims worth testing, a few topics and a small set of milestones (build + run), each with hand-derived tests, one captured run and a pass condition. Decides scope and downloads up front. Use when a new paper is added, when the user names a paper to rebuild, or before any code for a paper is written."
---

# Paper deconstruct

Turns a paper into a SHORT plan a builder can execute in one pass. Output is files, not a chat
summary. No code is written in this skill.

**Simple, not shallow.** The fewest steps that still prove every mechanism: each step is a
milestone that builds one topic with its tests, or runs it once at the planned scale with the
output captured. Rigor lives inside the step (hand-derived tests, a fixed tolerance, a captured
run), not in the number of steps.

Paths are relative to the paper folder `research_papers/<paper_name>/`.

## Budgets (hard limits; exceeding one needs a written reason in steps.md)

| Item | Target | Cap | Why |
|---|---|---|---|
| Topics | 4-6 | 8 | one topic = one idea of the paper that can run on its own |
| Steps | 1-2 per topic (build, then run if it needs a real run) | 20 | Mistral 7B had 99 steps: most were sub-steps that belonged inside one test file |
| Claims rows | the claims this rebuild will test, plus ONE grouped row per results table it will not | 15 | 52 rows of which 28 were "cited" or empty was noise |
| Not-stated decisions | only the ones that change code or a number | - | details filled from the official code go in one "from code" table, not one deviation each |
| Review cycles on the plan | 1 | 2 | fix every finding of the one review, then start building |

## Procedure

1. **Read the paper once, properly** (abstract, figures, method, experiments, appendix,
   footnotes). Write down the one-sentence contribution and the list of mechanisms the paper
   ADDS. Those mechanisms are the topics; standard parts (a normal attention layer, AdamW) are
   not topics of their own unless the paper changes them.
2. **Decide scope now, with costs** (with `laptop-fit`'s hardware facts in hand):
   - Which claims are tested here, at which rung (arithmetic, scaled, quantized, Colab).
   - Which are NOT, grouped by table ("Table 2 benchmark scores: needs the trained 7B model,
     4 GiB 4-bit file and about 2 h per benchmark: not attempted"), so nobody plans them later.
   - Every download the in-scope work needs: what, revision, size, which step, deleted when. A
     step that needs a file must name it in its inputs (Mistral's S47b hid two inputs; the plan
     had to be redone).
3. **Write `paper/paper-brief.md`** from [the template](assets/templates/paper-brief.md). Every
   entry carries its source (section, equation, table, figure). A value the paper does not state
   is `not stated`; a value taken from the official code is `from code` with file and line.
4. **Write `paper/claims.md`**: one row per in-scope claim, plus one grouped row per table or
   section that is out of scope. Columns: id, claim, paper value, where in the paper, planned run
   (same setup / scaled / quantized / Colab / none) and why, tolerance, our value, verdict,
   evidence file. Tolerance is fixed before the run (`reproduction-report`); our value, verdict
   and evidence stay empty until then.
5. **Write `paper/steps.md`** from [the template](assets/templates/steps.md): for each topic a
   BUILD step (code + its tests) and, only if the topic needs a real run, a RUN step (one
   captured run on a dataset or the real weights). Plus one CLOSE step (review, mutation check,
   page, seal). Every step passes the rules below.
6. **Hand off to `laptop-fit`** for `docs/scale-plan.md`, then **`paper-diagrams`** for the
   workflow and architecture diagrams, before code.

## Rules for a step

1. **One milestone.** A BUILD step delivers one topic: its code and every test for it. A RUN step
   delivers one captured run. Do not split a topic into a step per function.
2. **Tests are listed in the step, each with a hand-derived expected value** written in the row
   or the topic file (see `ml-testing`). "Runs without error" is not a test. Tests are written
   and seen failing (RED) before the code, once for the whole step.
3. **Every input is named**, including every download (with revision) and every earlier output.
4. **Paper source named**: section, equation, algorithm line, table.
5. **Pass condition a reviewer can check alone**: a command and the expected result, and for a
   RUN step the tolerance from `claims.md` and the output file it is captured to.
6. **A RUN step is first-time right**: it states its dry run (`--limit` on a fixture), its
   resource needs (RAM, disk, minutes) and its output paths under `results/<sprint>/`. It is
   repeated only if it fails a check written before it started.
7. **Depends only on earlier steps.**
8. **Model tier for the builder**: Haiku (mechanical), Sonnet (default), Opus (a loader, a loss
   or a metric where a subtle error changes every number).

## Done when

- [ ] `paper/paper-brief.md`, `paper/claims.md` and `paper/steps.md` exist, within the budgets
- [ ] Every in-scope claim is covered by a step; every out-of-scope result is in one grouped row
- [ ] Every download is listed with its size, step and deletion point
- [ ] Every decision that changes code or a number is in `docs/deviations.md`
- [ ] Topics are ordered, each with a folder under `topics/`
- [ ] One `fidelity-monitor` check of brief, claims and steps against the paper: PASS (or every
      finding fixed)
