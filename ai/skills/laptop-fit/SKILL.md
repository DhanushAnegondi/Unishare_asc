---
name: laptop-fit
description: "Decide how a paper's model is run on this laptop: scaled-down from scratch, a small pretrained sibling, a quantized checkpoint, or Google Colab as the last resort. Writes docs/scale-plan.md with what each choice keeps and loses. Use when the paper's model is larger than the laptop, before training or downloading any model."
---

# Laptop fit

The goal is the learning of the paper, not its parameter count. A paper about a 12 B or 70 B
model is still learned by running every mechanism it introduces at a size that fits. Pick the
lowest rung of the ladder that still shows the mechanism, and write down what that rung cannot
show.

Machine facts are in [hardware](references/hardware.md). Read them before choosing.

## The ladder (try in this order)

| Rung | What runs | Use it for | What it cannot show |
|---|---|---|---|
| L0 full | The paper's model as published | Small-model papers that fit as they are | Nothing |
| L1 scaled-down | The same architecture built here, with fewer layers, smaller width, shorter context, less data. Every mechanism of the paper stays. | Learning how the method works, ablations, training dynamics. Default rung. | Absolute scores of the paper; effects that only appear at scale |
| L2 small sibling | A small pretrained model of the same family (same architecture, fewer parameters) | Inference, probing, attention and activation analysis, LoRA fine-tuning | Behavior of the large model |
| L3 quantized | The published checkpoint, or the largest one that fits, in 4-bit form (GGUF with llama.cpp, or bitsandbytes) | Inference and evaluation of a real large checkpoint | Training; exact scores (quantization changes outputs); fp32 internals |
| L4 Colab | Notebook on a Colab GPU, files in `colab_<paper_name>/` | The one part that cannot fit on the laptop | Anything above the Colab GPU's memory |

Rules of the ladder
1. Laptop first. Colab is used only for a step that failed a measured fit check on the laptop,
   and only for that step. The rest of the paper stays on the laptop.
2. Rungs combine: a typical plan is L1 for the method and L3 for "see the real model answer".
3. A rung is chosen from a measured number, not a feeling: parameter count, bytes per parameter,
   peak memory from a dry run of one batch. Save the fit check output to
   `results/<sprint>/run/fit-check.out`.
4. When a model cannot run anywhere available (a 70 B model does not fit a free Colab GPU even at
   4-bit), say so in the scale plan. Its results are cited from the paper, marked cited, and the
   mechanism is learned at L1 or L2.

## Scaling down without losing the paper (L1)

Keep: every component, equation, loss term, training trick and ablation the paper introduces.
Shrink: layers, width, heads, context length, vocabulary, dataset size, steps.

- Shrink in the paper's own proportions where it gives them (head size, MLP ratio, warmup
  fraction). Record each changed value next to the paper value in `docs/scale-plan.md`.
- Keep the experiment's comparison, not its score. If the paper says "A beats B", run A and B at
  the same small scale, same budget, same seed, and report both numbers.
- Use a dataset small enough to finish a run in minutes to an hour: a subset of the paper's data
  when it is available on the Hugging Face Hub, otherwise the closest public substitute. A
  substitute is a deviation and is written down.
- The scaled config is a frozen dataclass next to the paper config, both in `src/<pkg>/config.py`,
  so the difference is one diff.

## Quantized models (L3)

- Fit estimate before download: file size is about parameters x bits / 8, plus overhead for
  context. A 4-bit file is roughly 0.6 GB per billion parameters. Check the real file size on the
  Hub before downloading and record it.
- Record the exact repo, file, quantization type and revision in `docs/scale-plan.md`.
- A quantized number is never compared with the paper as if it were the same model. Label it
  "quantized (<type>)" on the page.
- Models and data are downloaded by a committed script (`scripts/fetch_*.py`) into `data/` or
  `models/`, both ignored by git, with the sha256 written to `results/<sprint>/run/fetch.out`.

## Colab fallback (L4)

Create `colab_<paper_name>/` inside the paper folder only when a step needs it:

```
<paper_name>/colab_<paper_name>/
  README.md            why Colab, which steps, which runtime, how to run, expected time
  notebooks/NN_<topic>.ipynb   thin: installs, imports src code, runs one script, saves outputs
  src/                 a copy or pip-install of the paper package, never a second implementation
  data/                small inputs the notebook needs, or a fetch script
  concepts/            the topic notes the notebook covers
  outputs/             metrics JSON, logs and figures brought back from Colab
```

- The notebook runs the same code as the laptop. Logic lives in `src/`; a notebook cell never
  holds the only copy of anything.
- Results come back as files in `outputs/` and are read by the results page like any other run,
  labeled "Colab, <GPU>".
- The laptop test suite still covers the code. Colab changes where it runs, not whether it is
  tested.

## Write docs/scale-plan.md

Use [the template](assets/templates/scale-plan.md). It is required before any training run or
model download, and the `fidelity-monitor` agent checks every run against it.

## Done when

- [ ] `docs/scale-plan.md` exists with a rung per step group and a measured fit check
- [ ] Every changed value sits next to its paper value
- [ ] "What this cannot show" is filled in for every rung used
- [ ] `colab_<paper_name>/` exists only if a step failed the laptop fit check
