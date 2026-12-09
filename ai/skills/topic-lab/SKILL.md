---
name: topic-lab
description: "Take one topic of a paper (a mechanism, a loss, an algorithm, a training trick), explain it, implement it from scratch, test it against a hand-worked example and run it on a real dataset, with captured results. Use for every topic listed in a paper brief, or when the user asks to understand or execute a concept from a paper."
---

# Topic lab

One topic, understood and executed, before the next one starts. A topic is finished when a
reader can learn it from the page and a test would fail if the implementation were wrong.

Paths are relative to the paper folder. Each topic lives in `topics/NN-<topic>/`.

## The five parts of a topic

1. **Explain** in `topics/NN-<topic>/topic.md` ([template](assets/templates/topic.md)):
   - what problem the topic solves and what was used before it;
   - the idea in plain words, then the equation with the paper's number and symbols;
   - a worked example small enough to do by hand (3 tokens, a 2x2 matrix), every step shown.
     This example is the source of the test's expected values;
   - shapes at every stage for one concrete input.
2. **Test first.** Turn the worked example into tests in `tests/test_<topic>.py`, with the hand
   derivation in comments. Add the invariants the topic must keep (see `ml-testing`). Run them,
   save the failing output to `results/<sprint>/run/red-<topic>.out`.
3. **Implement from scratch** in `src/<pkg>/`. From scratch means the topic itself is written
   here; a library call that hides the topic is not allowed for that topic. Earlier topics and
   plain building blocks (`nn.Linear`, `nn.Embedding`) may be used. When a library has the same
   thing, add one test that the two agree on random input: that is a check, not the
   implementation.
4. **Run on real data.** One committed script `scripts/run_<topic>.py` and one `make` target run
   the topic on a real dataset at the scale in `docs/scale-plan.md`:
   - prefer the paper's dataset or a subset of it from the Hugging Face Hub; record repo,
     config, split, revision and row count in `results/<sprint>/run/fetch.out`;
   - write metrics to `results/<sprint>/metrics/<topic>.json` with the config, seed, git state,
     device and run time inside the file;
   - where the topic has an on/off switch, run both and keep both numbers (the ablation).
5. **Show.** Add the topic to the results page data: the explanation, the worked example, one
   interactive view of what the mechanism does on real input (an attention map, a loss curve,
   a before/after table), the measured numbers next to the paper's, and the limits.

## Rules

- One topic at a time, in the order of the brief. A topic may depend only on finished topics.
- No number is written by hand into `topic.md` or the page. Numbers come from metrics files.
- Say measured, cited or planned for every number. A paper value is cited with its table.
- A result that disagrees with the paper is reported as it is, with both numbers and the known
  differences in scale. It is never tuned until it agrees.
- Data and model downloads happen in a fetch script, never inside a test or at import.
- Keep the run short enough to repeat: minutes on this laptop. Long runs are a separate step.

## Done when

- [ ] `topic.md` filled, worked example present and checked by hand
- [ ] RED and GREEN output captured; mutation check kills a mutant in this topic's code
- [ ] Real-data run captured: fetch record, metrics JSON, run log
- [ ] Topic visible on the results page with an interactive view and the measured-vs-paper row
- [ ] `fidelity-monitor` returned PASS for this topic
