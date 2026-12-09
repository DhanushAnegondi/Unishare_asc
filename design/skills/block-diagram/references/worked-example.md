# Worked example: LLD figure of an order-ingest worker

Spec: [assets/ingest-worker.json](../assets/ingest-worker.json). Built with the generator in this skill; nothing hand-edited.

## Input situation

Plan stage of a ticket. The LLD names one worker process and its modules, all in the team's own code:
reader (batches of 500), validator (schema v3), dedup on `order_id` over a 10 minute window, writer doing an
idempotent upsert into the `orders` table. `max_workers = 8` in the job config. A dead-letter writer for rejected
rows is in the design but not built.

## Decisions

| Decision | Options weighed | Chosen, and the rule behind it |
|---|---|---|
| Tool | `stack-diagram`, `archify`, this skill | This skill. Every box is a code module, not a product, so no official logo is owed (`engineering-components` "Which skill does the job": paper-style block diagram; logos only where a named product appears). `archify` would add steps the LLD does not have. |
| Show 8 workers | 8 boxes; `stack: 8`; one `repeats[]` bracket | Bracket `8x` around the four modules. Eight copies repeat the same fact; `stack` back sheets mean "several of this one box", not "this chain runs N times". Label taken from `max_workers`, not estimated (step 1: source every label). |
| Dead-letter writer | Leave out; draw solid; draw marked | Drawn with a grey `planned` sub-line and a dashed arrow (step 1: mark unbuilt parts `planned`). The spec has no `planned` field: an unknown key is ignored, so the mark must be in the label. |
| Storage layer | No group; group around `out` only; group around `out` and `dlq` | `groups[]` "Storage" around both, since both are write targets. A group is a layer. |
| Arrow label | Label every edge; none; only the edge whose verb is not obvious | `upsert` on writer to table and `rejects` on validator to dead-letter. The rest read top to bottom. |

## Build, error, fix

First draft had the dedup box at `w: 160`.

```text
$ python3 scripts/build.py assets/ingest-worker.json out/ingest-worker.svg
assets/ingest-worker.json: label of node 'dedup' does not fit its box      (exit 1)
```

The width check is `len(widest line) * 0.6 * font px + 12`: the sub-line `key: order_id, 10 min window` is 28
characters at 10.5 px, so 176.4 + 12 = 188.4 px. Widened to `w: 200` to match the column, not to the minimum.

```text
$ python3 scripts/build.py assets/ingest-worker.json out/ingest-worker.svg
wrote out/ingest-worker.svg
wrote out/ingest-worker-dark.svg                            (exit 0)
```


## Checks the generator does not make

Read the produced geometry before rendering, because these pass validation either way:

- `8x` label: drawn at `x = bracket left - 8`, `text-anchor: end`. Bracket left is 140, so the label ends at 132 and
  starts near 116: inside the canvas. With the bracket left under about 24 px (label width 15.6 + 8) it is clipped.
- `rejects` label: placed right of the longest segment (the vertical drop at x 485), from x 491 to about 535 on a
  600 wide canvas. Arrow labels are not checked against the canvas edge.
- Light and dark differ only in the token block:
  `diff <(sed 's#/\*tokens\*/.*/\*end\*/##' out/ingest-worker.svg) <(sed 's#/\*tokens\*/.*/\*end\*/##' out/ingest-worker-dark.svg)` prints nothing.

## Produced artifact (excerpt of the spec)

```json
{"id": "dedup", "label": "Dedup\nkey: order_id, 10 min window",
 "x": 150, "y": 246, "w": 200, "h": 44, "kind": "accent"},
{"id": "dlq", "label": "Dead-letter writer\nplanned",
 "x": 400, "y": 430, "w": 170, "h": 44, "kind": "soft"}
...
{"from": "val", "to": "dlq", "label": "rejects", "dashed": true}
...
"groups": [{"id": "store", "label": "Storage", "nodes": ["out", "dlq"]}],
"repeats": [{"label": "8x", "nodes": ["read", "val", "dedup", "write"]}]
```

The validator-to-dead-letter arrow routes as an L (`M350 200 L485 200 L485 430`) because the two boxes share
neither an x nor a y range; its horizontal run leaves through the bracket's right side, which reads as "rejects
leave the worker".

## Report line

`PNG: out/ingest-worker.png, out/ingest-worker-dark.png. Checked: no clipped label, 8x inside canvas, every head on
a box edge, dashed edge into the planned box, dark as readable as light.` The PNG step needs `render_png.py` and
Chromium.

Checked: ran `python3 scripts/build.py assets/ingest-worker.json out/ingest-worker.svg` on Python 3.13 (exit 1 with
`w: 160`, exit 0 as committed), parsed both SVGs with `xml.dom.minidom`, ran the token diff. PNG render not run
(Chromium not installed).
