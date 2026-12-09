---
name: whiteboard
description: "Interactive HTML walkthrough (Next, Back, Play, Reset) from a JSON spec of captured steps. Use to step through a run or data flow."
---

# Whiteboard

One HTML page, one step at a time; no network or build step.

## Use

1. Write the spec from real captured values (a gate output, a log line). Never invent one: a value you do not have is left out, not guessed.
2. Run `python3 "${CLAUDE_SKILL_DIR}/scripts/build_whiteboard.py" SPEC.json OUT.html`.
3. Render to PNG and look: `uv run --no-project --with playwright==1.65.2 python "${CLAUDE_SKILL_DIR}/../block-diagram/scripts/render_png.py" OUT.html OUT.png --selector main` (`--theme dark` for dark). Fix layout in the spec and rerender; report generator bugs, never edit the script.

## Spec

`title`, `intro`, `nodes[]` (`id`, `label`), `steps[]` (`title`, `text`, `highlight`, `code`, `panels[]` of `label` and `text`). Example: `assets/dedup-gate.json`.

- `nodes` draw as a row; `highlight` names the node active in that step (or omit it).
- `code` is the command or output line shown in a block. `panels`: label and value cards.
- An unknown `highlight`, a node without an id, a duplicate id or no steps is an error.

## Controls

Next, Back, Play (auto-advance, stops at the end), Reset, left and right arrow keys. Light and dark follow `prefers-color-scheme`.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
