---
name: paper-results-page
description: "Build the interactive results page every paper must have: results/index.html with tabs for the paper map, architecture, each executed topic with an interactive view, measured-vs-paper numbers, tests and limits. Generated from captured files by a committed script. Use at the end of every sprint and whenever the user asks to see a paper's results."
---

# Paper results page

Every paper folder has one `results/index.html`. A reader learns the paper, what was run and
what came out from that page alone, without running anything.

## How it is built

1. The paper's own `scripts/build_results.py` reads captured files (brief, steps, scale plan,
   topic notes, `results/<sprint>/metrics/*.json`, `run/*.out`, test output, review) and writes
   `results/page-data.json`. It computes nothing new and types no number: every value is read
   from a file, and each value carries the file it came from.
2. `python .claude/skills/paper-results-page/scripts/build_page.py <paper>/results/page-data.json <paper>/results/index.html`
   puts that data into [the template](assets/template.html). The page is one self-contained file:
   no CDN, no network. Images are referenced by relative path under `results/`.
3. `make results` runs both. The page is never edited by hand.

## What the page shows (tabs)

| Tab | Content | Source |
|---|---|---|
| Overview | Paper, contribution, scale rung used, headline measured-vs-paper numbers, what the run cannot show | brief, scale plan, metrics |
| Steps | Every executable step with status, filterable | `paper/steps.md` |
| Architecture | PlantUML workflow and architecture, as-built stack-diagram | `docs/diagrams/`, `results/<sprint>/` |
| Topics | One view per topic: idea, equation, worked example, shapes, what was run, an interactive chart or heat map of the mechanism on real input, verbatim output, limits | `topics/*/topic.md`, metrics, run logs |
| Paper vs ours | Every claim: paper value, our value, verdict with its note, kind (arithmetic, scaled, measured, quantized, Colab, cited, not run) | `paper/claims.md`, metrics |
| Tests | Counts, mutation result, catalog, RED and GREEN files, review findings | `tests/CATALOG.md`, `run/*.out`, `review.md` |
| Limits | Deviations and everything not reproduced | `docs/deviations.md` |

## Data contract (`page-data.json`)

```
{
  "paper":   {"title", "authors", "year", "url", "contribution"},
  "generated": "<ISO time>", "sprint": "<name>",
  "scale":   {"rung", "summary", "plan_lines": [..], "cannot_show": [..]},
  "topics_executed": "<n> of <m> executed",
  "verdict_hints": {"<verdict>": "<qualifier line of that verdict's tile>"},
  "headline": [{"label", "measured", "cited", "unit", "kind", "source"}],
  "steps":   [{"id", "topic", "behavior", "source", "run_where", "status"}],
  "diagrams": [{"title", "kind", "src", "src_dark", "caption"}],
  "topics":  [{"id", "title", "source", "status", "idea", "equation", "worked_example",
               "shapes": [[stage, tensor, shape]],
               "run": {"dataset", "config", "command", "metrics_file", "where"},
               "results": [{"label", "measured", "cited", "unit", "kind", "source"}],
               "chart": {"title", "x_label", "y_label", "y_min"?, "series": [{"name", "x": [..], "y": [..]}]},
               "heatmap": {"title", "rows": [..], "cols": [..], "values": [[..]]},
               "output": "<verbatim terminal text>", "limits": [..]}],
  "claims":  [{"id", "claim", "paper_value", "our_value", "unit", "tolerance", "verdict", "kind",
               "source", "note"}],
  "tests":   {"total", "passed", "failed", "mutation": {"total", "killed", "survived"},
              "red_file", "green_file", "catalog": [{"test", "behavior", "catches", "status"}]},
  "review":  [{"n", "severity", "title", "status"}],
  "limits":  [..]
}
```

`chart`, `heatmap`, `output` and every list are optional per topic. A missing value is shown as
"not run", never as zero. `y_min` fixes the lower end of a chart's y axis (0 for rates and bytes);
without it the axis follows the data and the page says it does not start at 0. A topic that is
not executed has `status_note` (its own sections as written in `topic.md`, each `{title, text}`)
instead of the idea / equation / worked-example panels. A claim's `verdict` is the verdict word
and `note` the rest of its cell in `paper/claims.md`; a verdict is never derived from anything
but that cell.

## Rules

- No number on the page without a captured file. `kind` is one of `arithmetic` (computed from the
  paper's stated values, or a transcription or figure check: no model run), `scaled` (a run or
  test on a scaled or toy model), `measured` (ONLY a run on the paper's own model and setup),
  `quantized`, `colab`, `cited`, `not run`, and the page shows it as a badge beside the value.
- A comparison sentence ("A is better than B") shows both numbers and is generated, not typed.
- Each topic has at least one interactive view fed by real run data, not an illustration.
- The explanation text for a topic comes from its `topic.md`, so the page and the notes agree.
- Tests of the build script assert on unique markers in the generated data, not on text that the
  page chrome also contains.
- Render the page to PNG in light and dark (`stack-diagram/scripts/render_png.py --full-page`)
  and look at it before reporting. Check each tab: no overlap, no clipped table, charts readable,
  no empty section without a "not run" note.

## Done when

- [ ] `make results` rebuilds `page-data.json` and `index.html` from captured files only
- [ ] Every topic marked done has an interactive view and a measured-vs-paper row
- [ ] Page rendered, each tab inspected in light and dark
- [ ] `scripts/check_paper.py <paper_name>` passes
