# Worked example: icons for a six-topic menu

## Input situation

A docs site menu gets six topics: Kafka partitions, Snowflake streams, reconciliation, SCD type 2, partitioning,
CDC. The project has no icon registry yet; pages draw nothing inline so far.

## Decisions

| Topic | Choose rule | Icon | Alternatives rejected |
|---|---|---|---|
| Kafka partitions | 1: about one product | Apache Kafka's mark, from the project's own site | A log glyph: the topic is the product's feature |
| Snowflake streams | 1 | Snowflake's mark; its blue on white measures under 3:1, so the owner's alternate (white bug on Mid Blue) | Recolouring the blue darker: never recolour by eye |
| Reconciliation | 2: concept, show the mechanism | Two row stacks with an equals check | Magnifying glass, ticked clipboard: metaphors |
| SCD type 2 | 2 | Two version rows, the upper one struck through (closed), the lower one marked current | A clock: says time, not versioning |
| Partitioning | 2 | One table split into three vertical slices | A pie chart: reads as share of a total |
| CDC | 2 and 3 | A table with an arrow leaving one row | Reusing the partitioning slices with an arrow: rule 3, change the mechanism drawn |

## Registry

```js
// src/icons/registry.mjs: the only place a page or menu gets an icon from.
export const marks = {
  kafka: { file: 'marks/kafka.svg', source: 'https://kafka.apache.org (site logo file)', licence: 'https://www.apache.org/foundation/marks/' },
  snowflake: { file: 'marks/snowflake-white-on-mid-blue.svg', source: '<URL of the Snowflake brand page the file came from>', licence: 'Snowflake trademark guidelines', plate: 'owner alternate: white bug on Mid Blue' },
};
export const glyphs = { reconciliation: 'glyphs/reconciliation.svg', 'scd-type-2': 'glyphs/scd-type-2.svg',
  partitioning: 'glyphs/partitioning.svg', cdc: 'glyphs/cdc.svg' };
export const topics = {
  'kafka-partitions': { mark: 'kafka' }, 'snowflake-streams': { mark: 'snowflake' },
  reconciliation: { glyph: 'reconciliation' }, 'scd-type-2': { glyph: 'scd-type-2' },
  partitioning: { glyph: 'partitioning' }, cdc: { glyph: 'cdc' },
};
export const roles = { api: '--role-api', queue: '--role-queue', store: '--role-store', job: '--role-job' };
```

Role tokens hold one colour per generic role; the values live in the design file, not here.

## Concept glyphs (16 px grid, 1.5 px stroke, round joins, 2 px padding)

```html
<!-- reconciliation -->
<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2 4h3M2 8h3M2 12h3"/><path d="M11 4h3M11 8h3M11 12h3"/><path d="M7 7h2M7 9h2"/></svg>
<!-- scd-type-2 -->
<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.5" width="12" height="4" rx="1"/><path d="M4 4.5h8"/><rect x="2" y="9.5" width="12" height="4" rx="1"/><path d="M11 11.5h1"/></svg>
<!-- partitioning -->
<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="12" height="10" rx="1"/><path d="M6 3v10M10 3v10"/></svg>
<!-- cdc -->
<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="6" height="10" rx="1"/><path d="M2 8h6"/><path d="M10 8h4M12 6l2 2-2 2"/></svg>
```

## Checks

Glyph rules, run over a JSON map of name to SVG:

```python
"""Check concept glyphs: 16 grid, 1.5 stroke, round joins, 2 px padding, at most 5 shapes, none shared."""
import json
import re
import sys
import xml.etree.ElementTree as ET


def tag(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1]  # with or without the SVG namespace


SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


def numbers(el: ET.Element) -> list[float]:
    """Every coordinate an element touches."""
    a = el.attrib
    if tag(el) == "rect":
        x, y, w, h = (float(a[k]) for k in ("x", "y", "width", "height"))
        return [x, y, x + w, y + h]
    if tag(el) == "path":  # absolute M, relative h/v/l only: enough for these glyphs
        out, x, y = [], 0.0, 0.0
        for cmd, args in re.findall(r"([MhvlL])([^MhvlL]*)", a["d"]):
            v = [float(n) for n in re.findall(r"-?\d*\.?\d+", args)]
            for i in range(0, len(v), 2 if cmd in "MlL" else 1):
                if cmd == "M" or cmd == "L":
                    x, y = v[i], v[i + 1]
                elif cmd == "l":
                    x, y = x + v[i], y + v[i + 1]
                elif cmd == "h":
                    x += v[i]
                else:
                    y += v[i]
                out += [x, y]
        return out
    raise ValueError(f"unchecked shape {tag(el)}")


errors, seen = [], {}
for name, svg in json.load(open(sys.argv[1])).items():
    root = ET.fromstring(svg)
    a = root.attrib
    if a.get("viewBox") != "0 0 16 16":
        errors.append(f"{name}: viewBox {a.get('viewBox')}")
    if a.get("stroke-width") != "1.5" or a.get("stroke-linejoin") != "round":
        errors.append(f"{name}: stroke must be 1.5 with round joins")
    if a.get("stroke") != "currentColor" or a.get("fill") != "none":
        errors.append(f"{name}: concept glyphs are monochrome (currentColor, no fill)")
    shapes = [el for el in root.iter() if tag(el) in SHAPES]
    if len(shapes) > 5:
        errors.append(f"{name}: {len(shapes)} shapes")
    coords = [n for el in shapes for n in numbers(el)]
    if min(coords) < 2 or max(coords) > 14:
        errors.append(f"{name}: drawn outside the 2 px padding ({min(coords)}..{max(coords)})")
    key = "".join(ET.tostring(el, encoding="unicode") for el in shapes)
    if key in seen:
        errors.append(f"{name}: same glyph as {seen[key]}")
    seen[key] = name
print("\n".join(errors) or f"ok: {len(seen)} glyphs")
sys.exit(1 if errors else 0)
```

```js
import assert from 'node:assert/strict';
import { marks, glyphs, topics, roles } from './registry.mjs';
const used = Object.values(topics).map((t) => t.mark ?? t.glyph);
assert.equal(new Set(used).size, used.length, 'two topics share an icon');
for (const t of Object.values(topics)) assert.ok(t.mark ? marks[t.mark] : glyphs[t.glyph], `missing icon ${JSON.stringify(t)}`);
for (const [k, m] of Object.entries(marks)) assert.ok(m.source && m.licence, `${k}: no source or licence`);
assert.equal(new Set(Object.values(roles)).size, Object.keys(roles).length, 'two roles share a colour');
console.log(`ok: ${used.length} topics, ${Object.keys(roles).length} roles`);
```

Contrast of a mark on its ground (WCAG 2.x formula):

```python
"""WCAG 2.x contrast ratio between two sRGB hex colours."""
import sys


def luminance(hex_: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


print(f"{contrast(sys.argv[1], sys.argv[2]):.2f}:1")
```

Results:

```text
$ python3 check_icons.py glyphs.json              -> ok: 4 glyphs (exit 0)
  same SVG under a second name                    -> partition-pruning: same glyph as partitioning (exit 1)
  stroke-width 2                                  -> x: stroke must be 1.5 with round joins (exit 1)
  a slice line drawn from y 1 to 15               -> x: drawn outside the 2 px padding (1.0..15.0) (exit 1)
  namespaced SVG, row line from x 1               -> x: drawn outside the 2 px padding (1.0..14.0) (exit 1)
$ node check_registry.mjs                         -> ok: 6 topics, 4 roles (exit 0)
  cdc pointed at the partitioning glyph           -> AssertionError: two topics share an icon (exit 1)
$ python3 contrast.py '#29B5E8' '#ffffff'         -> 2.37:1, under 3:1: use the owner's alternate
```

Read the mark's fill from the official file, not from memory; `#29B5E8` is the value used here for the check.

Last step (Check): render all six at 16 and 32 px, rest and hover, on one sheet, and look at it. The hover state
is the page accent on concept glyphs only; marks stay in their own colours.

Checked: ran `check_icons.py` (Python 3.13) and `check_registry.mjs` (Node 22) on the files above and on the
listed mutations, and `contrast.py`. The sheet render was not run (Chromium not installed).
