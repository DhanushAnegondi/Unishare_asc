# Failure modes: block diagram

What goes wrong in a block diagram, and which of it `build.py` stops. Each row was reproduced against
`scripts/build.py`; the reproducing specs are below the table, and `tests/test_generators.py` runs them.

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Repeat label clipped | `6x` missing or cut on the left of the PNG | The label sits at bracket left minus 8 px with `text-anchor: end` | Keep the leftmost member box at least 34 px from the left edge (10 px bracket pad + 24 px label) | Build stops: `repeat label ... runs off the canvas` (R1) |
| Arrow label off the canvas | Label cut at the right or bottom edge | A vertical arrow near the right edge puts its label (`chars * 6.3` px) past `width` | Leave that room right of the arrow, or set `label_side: left` | Build stops: `arrow label ... runs off the canvas` (R2) |
| `over` or `under` lane outside the canvas | Arrow top or bottom run missing | The lane is 24 px past the higher (lower) box | Put boxes on an `over` route at `y >= 24`, or 24 px above `height` for `under` | Build stops: `arrow ... leaves the canvas` (R3) |
| Label fits the estimate, not the font | Text runs past the box edge in the PNG only | Width is estimated at 0.6 x font size per character; wide capitals (W, M) and the 600 weight run wider | Size boxes for the real string, mixed case; recheck any label in capitals | Not caught by the build: R4 exits 0, so read a 4x crop of the box in the PNG |
| `planned` written as a field | Unbuilt part would look built | The spec has no planned field and no `planned` kind | Put `planned` in the grey sub-line and dash the arrows into it | Build stops on the unknown key or kind, and names the known ones (R5) |
| Self-arrow | A line would run through its own box | A loop has no route in this generator | Model a loop as a labelled arrow to a separate box, or leave it to prose | Build stops: `points at its own box` (R6) |
| Group without a label | No layer name; the build once failed with a raw `KeyError` | Every group is a named layer | Give every group an `id` and a `label` | Build stops: `group 0 needs 'label'` (R7) |
| Arrow head on a back sheet | Head lands on the rear sheet's top edge, a few px right of the front face centre | `bbox` includes stack sheets, so an arrow from above ends at the rear sheet's top at the bbox centre | Enter a stacked box from below or the side, or accept and say so | Compare the arrow end `x` with `node.x + node.w/2` in the SVG |
| Arrow label on another arrow | Two labels or a label and a line overlap | Labels are checked against boxes and group labels only, not other arrows or repeat labels | One label per crowded lane; move one with `label_side` | 4x crop of every labelled arrow in the PNG |
| Output folder missing | Files land in a folder nobody looks in | `build.py` creates missing parent folders of `OUT.svg` | Write into the folder the report names | The `wrote` lines print the full paths |
| Dark build edited by hand | Light and dark disagree on a later rebuild | Only the token block may differ; a rebuild overwrites hand edits | Fix the spec, rebuild both | `diff <(sed 's#/\*tokens\*/.*/\*end\*/##' OUT.svg) <(sed 's#/\*tokens\*/.*/\*end\*/##' OUT-dark.svg)` prints nothing |

## Reproducing specs (R4 exits 0; the rest exit 1 with the reason)

```json
R1 {"width":300,"height":200,"nodes":[{"id":"a","label":"A","x":12,"y":40,"w":100,"h":36}],"repeats":[{"label":"12x","nodes":["a"]}]}
R2 {"width":200,"height":200,"nodes":[{"id":"a","label":"A","x":100,"y":20,"w":90,"h":36},{"id":"b","label":"B","x":100,"y":120,"w":90,"h":36}],"arrows":[{"from":"a","to":"b","label":"rows per second"}]}
R3 {"width":400,"height":200,"nodes":[{"id":"a","label":"A","x":20,"y":10,"w":90,"h":36},{"id":"m","label":"M","x":150,"y":10,"w":90,"h":36},{"id":"b","label":"B","x":280,"y":10,"w":90,"h":36}],"arrows":[{"from":"a","to":"b","route":"over"}]}
R4 {"width":300,"height":200,"nodes":[{"id":"a","label":"WWWWWWWWWWWWWW","x":40,"y":80,"w":120,"h":36}]}
R5 {"width":300,"height":120,"nodes":[{"id":"a","label":"Serving API","x":20,"y":40,"w":120,"h":36,"planned":true,"kind":"planned"}]}
R6 {"width":300,"height":200,"nodes":[{"id":"a","label":"A","x":40,"y":80,"w":100,"h":36}],"arrows":[{"from":"a","to":"a"}]}
R7 {"width":300,"height":200,"nodes":[{"id":"a","label":"A","x":40,"y":80,"w":100,"h":36}],"groups":[{"id":"g","nodes":["a"]}]}
```

Before 2026-11-28 all but R7 exited 0: R1 wrote `<text x="-6" ...>12x</text>`, R3 wrote
`M65 10 L65 -14 L325 -14 L325 10`, and R7 crashed with `KeyError`. Fix such bugs in this repository, with a test,
never in the installed copy.
