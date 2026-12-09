# Failure modes: topic icons

The checkers in the [worked example](worked-example.md) cover rows 2 and 8; the rest need the built page or the
icon sheet.

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Duplicate ids across inlined marks | A second mark shows the first one's gradient or clip, or loses colour | Official SVGs reuse short ids (`id="a"` on a gradient); inlining two puts both in one document | Prefix every id per mark when inlining (SVGO `prefixIds`); no drawn path changes | In the page: ids from `document.querySelectorAll('[id]')` contain no duplicate |
| Mixed grids | One icon looks heavier or lighter than its neighbours | A 24-grid library glyph (Lucide: stroke 2 on 24) dropped into the 16-grid set renders at about 1.33 px | Redraw on 16 or keep the library set out of the topic menu | Every concept glyph has `viewBox="0 0 16 16"` and `stroke-width="1.5"` (checker) |
| Wordmark at menu size | Product mark is an unreadable smear at 16 px | The wide lockup used where a square glyph exists | Use the owner's square mark for icon slots; wordmarks only where width allows | A mark whose `viewBox` is much wider than tall is a wordmark: check before use |
| Single-colour mark vanishes in dark | Black mark on a dark ground | Brand colour checked only on white | Use the owner's light alternate on dark grounds | `contrast.py <mark fill> <dark ground>` is at least 3:1 |
| Sticky hover on touch | Accent stays on a concept glyph after a tap on a phone | `:hover` rules outside a hover media query | Put hover colour in `@media (hover:hover)`; give `:focus-visible` the same accent | `grep -n ':hover' <css>` lines all sit inside `@media (hover:hover)` |
| Icon announced twice or as "image" | Screen reader reads the icon and then the label | Decorative SVG without `aria-hidden` | `aria-hidden="true"` and `focusable="false"` on icons beside a label | `document.querySelectorAll('nav svg:not([aria-hidden="true"])').length === 0` |
| Brand mark in a role slot | AWS's S3 icon stands for a generic "store" | Picking the nearest picture | Role map points only at role glyphs; a mark only for that product | No role map entry references a file under `marks/` |
| Two topics, one picture | Two menu rows look the same at 16 px | Same glyph reused, or two near-identical drawings of different mechanisms | Draw a different mechanism (Choose rule 3) | Exact copies: the glyph checker and the registry test; near copies: the 16 px sheet, side by side |
| Grey fallback | A generic part renders as a grey box | Role missing from the role map; the component's default branch | No default branch: an unknown role fails the build | A test that renders every node type and counts fallback icons, expecting 0 |
| Icon drawn in a page | A one-off SVG in a menu file, outside the set | Faster than adding to the registry | Pages import from the registry only | `grep -rln '<svg' src/ --include='*.tsx'` lists only files under the registry folder |
| Vendor icon package committed | The whole AWS, Google Cloud or Azure package in the repo | Unzipped into the project to pick one icon | Inline only the marks used; keep packages and loose files out (redistribution unconfirmed, per `stack-diagram`) | Every file under the marks folder is referenced by the registry |
