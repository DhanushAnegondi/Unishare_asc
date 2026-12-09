---
name: block-diagram
description: "Paper-style block diagram (modules, layers) from a JSON spec to SVG and PNG. Use for HLD or LLD figures; not product logos (stack-diagram)."
---

# Block diagram

One self-contained SVG per theme (thin strokes, soft fills, sans labels), differing only in the token block.

1. Write the spec. Place every box by hand (`x`, `y`, `w`, `h`, pixels). Worked spec: `assets/encoder.json` (stack, Nx, labelled arrow). Source every label from the design or code; mark unbuilt parts `planned` in the sub-line (there is no `planned` field).
   - `nodes[]`: `id`, `label` (`\n` starts a grey sub-line), `kind` `box|accent|soft`, `stack` n for back sheets.
   - `arrows[]`: `from`, `to`, `label`, `dashed`, `route` `auto|over|under`, `label_side` `left|right|above|below`.
   - `groups[]`: `id`, `label`, `nodes[]`, `label_align` `left|right`. A group is a layer.
   - `repeats[]`: `label` (`6x`), `nodes[]`. A dashed bracket around the member boxes.
2. Build. It stops, naming the reason, on an unknown id, key or kind, overlapping boxes, a label wider than its box, an arrow through a box or a group label, an arrow, label or bracket off the canvas, a group or bracket enclosing a box it does not list.
3. Render both PNGs and read them.
4. Fix what you see in the spec and render again. Never hand-edit the SVG; fix a generator bug in this repository, with a test.

```bash
python3 "${CLAUDE_SKILL_DIR}/scripts/build.py" SPEC.json OUT.svg
uv run --no-project --with playwright==1.65.2 python "${CLAUDE_SKILL_DIR}/scripts/render_png.py" OUT.svg OUT.png  # again for OUT-dark.svg
```

`build.py` (stdlib, Python 3.10+) writes `OUT.svg` and `OUT-dark.svg` (`--theme light|dark` writes one) and creates the folder. `render_png.py` also takes `.html` (selector `.canvas`, `--theme dark`) and `--scale` (default 2). New machine: `uv run --no-project --with playwright==1.65.2 playwright install chromium`.

## Done when

- `build.py` exits 0 on the spec.
- Both PNGs exist and you read them: no clipped label, no arrow through a box, every arrow head lands on a box edge, dark as readable as light.
- The ticket or report names the PNG paths and what you checked in them.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
