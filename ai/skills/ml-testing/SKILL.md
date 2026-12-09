---
name: ml-testing
description: "Verify model, tokenizer, data and training code with tests that can fail for a real defect: hand-derived expectations, invariants, tiny-overfit checks, determinism and a mutation check. Use when writing or reviewing tests for ML/DL code here."
---

# ML testing

Adapted from the `pipeline-testing` skill of the data projects. The discipline is the same
(tests first, RED seen, hand-derived expectations, mutation check); the scenarios are ML ones.

## Rules

Process
1. Write the test before the code. Capture the failing run to `results/<sprint>/run/red*.out`,
   implement, capture `green.out`. A test never seen failing is unproven.
2. RED from a missing module proves a signature only. Behavioral proof is the mutation check.
3. Every test is listed in `tests/CATALOG.md`: test, behavior, the break it catches, layer,
   sprint, RED seen, GREEN.
4. Test names state behavior: `test_changing_a_future_token_leaves_earlier_logits_unchanged`.
5. A bug fix starts with a failing test that reproduces it.

Expectations
6. Expected values are derived by hand from a tiny fixture (a 3-symbol corpus, a 2-token batch,
   a 1-layer model with weights set in the test), never by calling the code under test or a copy
   of its logic. Show the derivation in a comment.
7. Use exact equality for integers and token ids; `pytest.approx` / `torch.allclose` with a stated
   tolerance for floats. Never assert only "loss is a float" or "output is not None".
8. Seed everything a test relies on (`torch.manual_seed`, a `torch.Generator`). No test depends on
   wall clock, network, GPU presence or test order. GPU-only checks carry `@pytest.mark.gpu` and skip
   cleanly on CPU.

What must be pinned (state "not applicable" with a reason instead of skipping)
9. Tokenizer: encode/decode round trip on text with newlines, punctuation and non-ASCII; unknown
   symbol behavior; vocabulary size; determinism of training (same corpus, same merges); save/load.
10. Data: train/validation split has no overlap and loses no characters; a batch target is the
    input shifted by exactly one position; batches never read past the end of the split.
11. Model shape and size: output shape; parameter count equal to a hand-computed formula.
12. Causality: changing token t+1 leaves logits at positions <= t unchanged (the test that
    catches a missing or wrong attention mask).
13. Loss sanity: loss of an untrained model is close to ln(vocab_size); cross-entropy on a
    hand-built logits tensor equals the hand-computed value.
14. Learning: a tiny model overfits one fixed batch to near-zero loss in a bounded number of steps
    (catches broken gradients, a detached graph, a wrong optimizer step). Mark `slow` if > 5 s.
15. Sampling: temperature 0 / greedy is deterministic; top-k never returns a token outside the top
    k; a fixed seed reproduces the sample; generation never exceeds the context window.
16. Checkpoint: save then load gives identical logits; config travels with the weights.
17. Metrics: every reported metric (loss, perplexity, bits per character, accuracy, F1) has a test
    against a hand-computed value, including the unit conversion.
18. Evaluation leakage: metrics are computed on data the model never trained on; a test pins the
    split boundary.
19. Serving: the HTTP handler is tested through the framework's test client with a tiny model
    built in the test; bad input (empty prompt, out-of-range temperature) returns a clear 4xx.

Mutation check
20. Before done, break the code on purpose: remove the causal mask, shift targets by 0 or 2,
    swap train/validation, drop the positional embedding, skip `optimizer.step()`, break top-k.
    At least one test must fail for each. A surviving mutant means a missing or weak test.
    `scripts/mutation_check.py` applies each mutation, runs the suite, restores the file and
    reports killed/survived; output goes to `results/<sprint>/run/mutation.out`.

## Do / Don't

| Do | Don't |
|---|---|
| Build a tiny model in the test (2 layers, 16 dims) | Load a trained checkpoint in a unit test |
| Derive the expected number by hand in a comment | Recompute it with the same function |
| Assert on a property that a specific bug breaks | Assert that code "runs without error" |
| Keep the suite under ~60 s on CPU | Train for minutes inside the gating suite |
| Use unique markers when asserting on generated HTML | Substring-match text that page chrome also contains |

## Checklist (pre-done)

- [ ] Tests written first; RED and GREEN output captured
- [ ] Rules 9-19 pinned or marked not applicable with a reason
- [ ] Expected values hand-derived; each test names the break it catches
- [ ] Mutation check run; every mutant killed or the survivor explained
- [ ] `tests/CATALOG.md` matches the tests on disk
- [ ] Suite passes on CPU with no network
