"""Turn a JSON block-diagram spec into one self-contained SVG, paper style.

    python build.py SPEC.json OUT.svg [--theme light|dark]

Without --theme it writes OUT.svg (light) and OUT-dark.svg (dark). The two files differ only
in the token block between /*tokens*/ and /*end*/.

Spec (all coordinates are pixels, top-left origin):
    width, height          canvas size
    title                  optional, goes into <title>
    nodes[]                id, label ("\\n" starts a sub-line), x, y, w, h,
                           kind: box | accent | soft (default box), stack: n (back sheets)
    arrows[]               from, to, label, dashed, route: auto | over | under,
                           label_side: right | left (vertical) or above | below (horizontal)
    groups[]               id, label, nodes[], label_align: left | right (rectangle around nodes)
    repeats[]              label ("6x"), nodes[]   thin bracket with the repeat count
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from html import escape
from itertools import pairwise
from pathlib import Path
from typing import Any

THEMES = {
    "light": {
        "bg": "#ffffff",
        "ink": "#1f2937",
        "muted": "#6b7280",
        "line": "#374151",
        "fill": "#ffffff",
        "accent-fill": "#e0ecff",
        "soft-fill": "#f1f3f5",
        "accent": "#2563eb",
        "group-line": "#9ca3af",
        "group-fill": "#f8f9fb",
    },
    "dark": {
        "bg": "#10151c",
        "ink": "#e5e7eb",
        "muted": "#9ca3af",
        "line": "#cbd5e1",
        "fill": "#1a212b",
        "accent-fill": "#1e3a6b",
        "soft-fill": "#232b36",
        "accent": "#7aa7ff",
        "group-line": "#4b5563",
        "group-fill": "#151b23",
    },
}

LABEL_PX, SUB_PX, LINE_H = 12, 10.5, 14
CHAR_W = 0.6  # estimated glyph width as a share of the font size
BOX_PAD_X, BOX_PAD_Y = 6, 5
GROUP_PAD = {"side": 16, "top": 48, "bottom": 16}
REPEAT_PAD = 10
STACK_STEP = 6
OVER_RISE = 24

KEYS = {
    "spec": {"width", "height", "title", "nodes", "arrows", "groups", "repeats"},
    "node": {"id", "label", "x", "y", "w", "h", "kind", "stack"},
    "arrow": {"from", "to", "label", "dashed", "route", "label_side"},
    "group": {"id", "label", "nodes", "label_align"},
    "repeat": {"label", "nodes"},
}
REQUIRED = {
    "spec": {"width", "height", "nodes"},
    "node": {"id", "label", "x", "y", "w", "h"},
    "arrow": {"from", "to"},
    "group": {"id", "label", "nodes"},
    "repeat": {"label", "nodes"},
}
CHOICES = {
    ("node", "kind"): {"box", "accent", "soft"},
    ("arrow", "route"): {"auto", "over", "under"},
    ("arrow", "label_side"): {"right", "left", "above", "below"},
    ("group", "label_align"): {"left", "right"},
}

Rect = tuple[float, float, float, float]  # x, y, w, h
Point = tuple[float, float]


class SpecError(ValueError):
    pass


def num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def lines(label: str) -> list[str]:
    return label.split("\n")


def face(n: dict[str, Any]) -> Rect:
    return n["x"], n["y"], n["w"], n["h"]


def bbox(n: dict[str, Any]) -> Rect:
    """Front face plus the back sheets, which rise to the upper right."""
    extra = STACK_STEP * (n.get("stack", 1) - 1)
    return n["x"], n["y"] - extra, n["w"] + extra, n["h"] + extra


def inside(a: Rect, b: Rect) -> bool:
    """True if the open interiors of two rectangles share area."""
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def members(spec: dict[str, Any], key: str) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    by_id = {n["id"]: n for n in spec["nodes"]}
    out = []
    for item in spec.get(key, []):
        missing = [i for i in item["nodes"] if i not in by_id]
        if missing:
            raise SpecError(f"{key[:-1]} {item.get('label')!r} names unknown node {missing[0]!r}")
        out.append((item, [by_id[i] for i in item["nodes"]]))
    return out


def span(nodes: list[dict[str, Any]], side: float, top: float, bottom: float) -> Rect:
    boxes = [bbox(n) for n in nodes]
    x0 = min(b[0] for b in boxes) - side
    y0 = min(b[1] for b in boxes) - top
    x1 = max(b[0] + b[2] for b in boxes) + side
    y1 = max(b[1] + b[3] for b in boxes) + bottom
    return x0, y0, x1 - x0, y1 - y0


def group_rect(nodes: list[dict[str, Any]]) -> Rect:
    return span(nodes, GROUP_PAD["side"], GROUP_PAD["top"], GROUP_PAD["bottom"])


def repeat_rect(nodes: list[dict[str, Any]]) -> Rect:
    return span(nodes, REPEAT_PAD, REPEAT_PAD, REPEAT_PAD)


def path_points(src: dict[str, Any], dst: dict[str, Any], route: str) -> list[Point]:
    sx, sy, sw, sh = bbox(src)  # sheets included, so an arrow never runs over them
    dx, dy, dw, dh = bbox(dst)
    if route in ("over", "under"):
        up = route == "over"
        ys, yd = (sy, dy) if up else (sy + sh, dy + dh)
        lane = (min(ys, yd) - OVER_RISE) if up else (max(ys, yd) + OVER_RISE)
        cx_s, cx_d = sx + sw / 2, dx + dw / 2
        return [(cx_s, ys), (cx_s, lane), (cx_d, lane), (cx_d, yd)]
    x_lo, x_hi = max(sx, dx), min(sx + sw, dx + dw)
    if x_hi > x_lo:
        x = (x_lo + x_hi) / 2
        if sy + sh <= dy:
            return [(x, sy + sh), (x, dy)]
        return [(x, sy), (x, dy + dh)]
    y_lo, y_hi = max(sy, dy), min(sy + sh, dy + dh)
    if y_hi > y_lo:
        y = (y_lo + y_hi) / 2
        if sx + sw <= dx:
            return [(sx + sw, y), (dx, y)]
        return [(sx, y), (dx + dw, y)]
    scy, dcx = sy + sh / 2, dx + dw / 2
    x0 = sx + sw if sx + sw <= dx else sx
    y1 = dy if sy + sh <= dy else dy + dh
    return [(x0, scy), (dcx, scy), (dcx, y1)]


def check_shape(spec: dict[str, Any]) -> None:
    """Unknown keys, missing keys and unknown choices fail: a typo must not render as a plain box."""
    if not isinstance(spec, dict):
        raise SpecError("the spec must be a JSON object")
    items = [("spec", "spec", spec)]
    for key in ("nodes", "arrows", "groups", "repeats"):
        if not isinstance(spec.get(key, []), list):
            raise SpecError(f"{key} must be a list")
        items += [(key[:-1], f"{key[:-1]} {i}", item) for i, item in enumerate(spec.get(key, []))]
    for kind, where, item in items:
        if not isinstance(item, dict):
            raise SpecError(f"{where} must be an object")
        unknown = sorted(set(item) - KEYS[kind])
        if unknown:
            raise SpecError(f"{where} has unknown key {unknown[0]!r}; known: {', '.join(sorted(KEYS[kind]))}")
        missing = sorted(REQUIRED[kind] - set(item))
        if missing:
            raise SpecError(f"{where} needs {missing[0]!r}")
        for (k, field), allowed in CHOICES.items():
            if k == kind and field in item and item[field] not in allowed:
                raise SpecError(f"{where}: {field} {item[field]!r} is not one of {', '.join(sorted(allowed))}")


def on_canvas(r: Rect, spec: dict[str, Any]) -> bool:
    return r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= spec["width"] and r[1] + r[3] <= spec["height"]


def check_nodes(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    for n in spec["nodes"]:
        if n["id"] in seen:
            raise SpecError(f"duplicate node id {n['id']!r}")
        seen[n["id"]] = n
        if not on_canvas(bbox(n), spec):
            raise SpecError(f"node {n['id']!r} is outside the canvas")
        rows = lines(n["label"])
        widest = max(len(r) * CHAR_W * (LABEL_PX if i == 0 else SUB_PX) for i, r in enumerate(rows))
        if widest + 2 * BOX_PAD_X > n["w"] or len(rows) * LINE_H + 2 * BOX_PAD_Y > n["h"]:
            raise SpecError(f"label of node {n['id']!r} does not fit its box")
    ids = list(seen)
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if inside(bbox(seen[a]), bbox(seen[b])):
                raise SpecError(f"nodes {a!r} and {b!r} overlap")
    return seen


def group_label_rect(g: dict[str, Any], rect: Rect) -> Rect:
    w = len(g["label"]) * CHAR_W * 11 * 1.08
    left = rect[0] + rect[2] - 10 - w if g.get("label_align") == "right" else rect[0] + 10
    return left, rect[1] + 6, w, 14


def label_spot(pts: list[Point], side: str) -> tuple[float, float, str]:
    """Anchor of an arrow label: beside the longest segment, never on the line."""
    segs = list(pairwise(pts))
    (x0, y0), (x1, y1) = max(segs, key=lambda s: abs(s[1][0] - s[0][0]) + abs(s[1][1] - s[0][1]))
    if x0 == x1:
        mid = (y0 + y1) / 2 + 4
        return (x0 - 6, mid, "end") if side == "left" else (x0 + 6, mid, "start")
    mid = (x0 + x1) / 2
    return (mid, y0 + 14, "middle") if side == "below" else (mid, y0 - 6, "middle")


def label_rect(text: str, spot: tuple[float, float, str]) -> Rect:
    x, y, anchor = spot
    w = len(text) * CHAR_W * SUB_PX
    left = {"start": x, "end": x - w, "middle": x - w / 2}[anchor]
    return left, y - 10, w, 13


def check_arrows(spec: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> None:
    group_labels = [group_label_rect(g, group_rect(nodes)) for g, nodes in members(spec, "groups")]
    for a in spec.get("arrows", []):
        for end in (a["from"], a["to"]):
            if end not in by_id:
                raise SpecError(f"arrow names unknown node {end!r}")
        if a["from"] == a["to"]:
            raise SpecError(f"arrow {a['from']}->{a['to']} points at its own box; draw a loop as an arrow to another box")
        pts = path_points(by_id[a["from"]], by_id[a["to"]], a.get("route", "auto"))
        if not all(0 <= px <= spec["width"] and 0 <= py <= spec["height"] for px, py in pts):
            raise SpecError(f"arrow {a['from']}->{a['to']} leaves the canvas; give its route room or move the boxes")
        for (x0, y0), (x1, y1) in pairwise(pts):
            seg = (min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0))
            for n in spec["nodes"]:
                if n["id"] not in (a["from"], a["to"]) and inside(seg, bbox(n)):
                    raise SpecError(f"arrow {a['from']}->{a['to']} crosses node {n['id']!r}")
            if any(inside(seg, r) for r in group_labels):
                raise SpecError(f"arrow {a['from']}->{a['to']} runs through a group label")
        if a.get("label"):
            r = label_rect(a["label"], label_spot(pts, a.get("label_side", "")))
            if not on_canvas(r, spec):
                raise SpecError(f"arrow label {a['label']!r} runs off the canvas; use label_side or widen it")
            if any(inside(r, bbox(n)) for n in spec["nodes"]) or any(
                inside(r, g) for g in group_labels
            ):
                raise SpecError(f"arrow label {a['label']!r} collides with a box or a group label")


def repeat_label_rect(r: dict[str, Any], box: Rect) -> Rect:
    """The count sits left of the bracket, right-aligned, 13px semibold."""
    w = len(r["label"]) * CHAR_W * 13 * 1.08
    return box[0] - 8 - w, box[1] + box[3] / 2 - 9, w, 13


def check_enclosures(spec: dict[str, Any]) -> None:
    for key, rect_of in (("groups", group_rect), ("repeats", repeat_rect)):
        for item, nodes in members(spec, key):
            r = rect_of(nodes)
            if key == "repeats":
                r_label = repeat_label_rect(item, r)
                if not on_canvas(r_label, spec):
                    raise SpecError(f"repeat label {item['label']!r} runs off the canvas; move its boxes right")
            if not on_canvas(r, spec):
                raise SpecError(f"{key[:-1]} {item.get('label')!r} is outside the canvas")
            for n in spec["nodes"]:
                if n["id"] not in item["nodes"] and inside(r, bbox(n)):
                    raise SpecError(f"{key[:-1]} {item.get('label')!r} encloses node {n['id']!r}")


def validate(spec: dict[str, Any]) -> None:
    check_shape(spec)
    by_id = check_nodes(spec)
    check_arrows(spec, by_id)
    check_enclosures(spec)


def tokens(theme: str) -> str:
    body = ";".join(f"--{k}:{v}" for k, v in THEMES[theme].items())
    return f"/*tokens*/svg{{{body}}}/*end*/"


STYLE = """
svg{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}
.bg{fill:var(--bg)}
.box rect{fill:var(--fill);stroke:var(--line);stroke-width:1}
.box rect.sheet{fill:var(--soft-fill)}
.box[data-kind=accent] rect{fill:var(--accent-fill);stroke:var(--accent)}
.box[data-kind=soft] rect{fill:var(--soft-fill)}
.box text{fill:var(--ink);font-size:12px;text-anchor:middle}
.box .t1{font-weight:600}
.box .t2{font-size:10.5px;fill:var(--muted)}
.group rect{fill:var(--group-fill);stroke:var(--group-line);stroke-width:1}
.group text{fill:var(--muted);font-size:11px;font-weight:600}
.repeat rect{fill:none;stroke:var(--line);stroke-width:1;stroke-dasharray:5 3}
.repeat text{fill:var(--ink);font-size:13px;font-weight:600;text-anchor:end}
.arrow path{fill:none;stroke:var(--line);stroke-width:1.2}
.arrow.dashed path{stroke-dasharray:4 3}
.arrow text{fill:var(--muted);font-size:10.5px;paint-order:stroke;stroke:var(--bg);
stroke-width:4px;stroke-linejoin:round}
marker path{fill:var(--line)}
"""


def tag(name: str, inner: str = "", **attrs: Any) -> str:
    """One XML element. A trailing underscore on a key avoids Python keywords (class_)."""
    spelled = "".join(
        f' {k.rstrip("_").replace("_", "-")}="{escape(str(v))}"' for k, v in attrs.items()
    )
    return f"<{name}{spelled}>{inner}</{name}>" if inner else f"<{name}{spelled}/>"


def rect(r: Rect, rx: int, **attrs: Any) -> str:
    x, y, w, h = r
    return tag("rect", x=num(x), y=num(y), width=num(w), height=num(h), rx=rx, **attrs)


def box_svg(n: dict[str, Any]) -> str:
    x, y, w, h = face(n)
    parts = []
    for i in range(n.get("stack", 1) - 1, 0, -1):
        s = STACK_STEP * i
        parts.append(rect((x + s, y - s, w, h), 3, class_="sheet"))
    parts.append(rect((x, y, w, h), 3))
    rows = lines(n["label"])
    top = y + h / 2 - len(rows) * LINE_H / 2 + LINE_H * 0.78
    spans = "".join(
        tag(
            "tspan",
            escape(r),
            class_=f"t{1 if i == 0 else 2}",
            x=num(x + w / 2),
            y=num(top + i * LINE_H),
        )
        for i, r in enumerate(rows)
    )
    parts.append(tag("text", spans))
    return tag("g", "".join(parts), class_="box", data_id=n["id"], data_kind=n.get("kind", "box"))


def arrow_svg(a: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> str:
    pts = path_points(by_id[a["from"]], by_id[a["to"]], a.get("route", "auto"))
    d = " ".join(f"{'M' if i == 0 else 'L'}{num(px)} {num(py)}" for i, (px, py) in enumerate(pts))
    parts = [tag("path", d=d, marker_end="url(#head)")]
    if a.get("label"):
        tx, ty, anchor = label_spot(pts, a.get("label_side", ""))
        parts.append(tag("text", escape(a["label"]), x=num(tx), y=num(ty), text_anchor=anchor))
    cls = "arrow dashed" if a.get("dashed") else "arrow"
    return tag("g", "".join(parts), class_=cls, data_from=a["from"], data_to=a["to"])


def group_svg(g: dict[str, Any], nodes: list[dict[str, Any]]) -> str:
    x, y, w, _ = (r := group_rect(nodes))
    right = g.get("label_align") == "right"
    label = tag(
        "text",
        escape(g["label"]),
        x=num(x + w - 10 if right else x + 10),
        y=num(y + 17),
        text_anchor="end" if right else "start",
    )
    return tag("g", rect(r, 6) + label, class_="group", data_id=g["id"])


def repeat_svg(r: dict[str, Any], nodes: list[dict[str, Any]]) -> str:
    x, y, _, h = (box := repeat_rect(nodes))
    label = tag("text", escape(r["label"]), x=num(x - 8), y=num(y + h / 2 + 4))
    return tag("g", rect(box, 6) + label, class_="repeat")


def render(spec: dict[str, Any], theme: str = "light") -> str:
    if theme not in THEMES:
        raise SpecError(f"unknown theme {theme!r}; use light or dark")
    validate(spec)
    by_id = {n["id"]: n for n in spec["nodes"]}
    w, h = spec["width"], spec["height"]
    marker = tag(
        "marker",
        tag("path", d="M0 1 L10 5 L0 9 z"),
        id="head",
        viewBox="0 0 10 10",
        refX=9,
        refY=5,
        markerWidth=7,
        markerHeight=7,
        orient="auto",
    )
    body = [
        tag("title", escape(spec.get("title", "block diagram"))),
        f"<style>{tokens(theme)}{STYLE}</style>",
        tag("defs", marker),
        tag("rect", class_="bg", width=w, height=h),
        *(group_svg(g, nodes) for g, nodes in members(spec, "groups")),
        *(repeat_svg(r, nodes) for r, nodes in members(spec, "repeats")),
        *(box_svg(n) for n in spec["nodes"]),
        *(arrow_svg(a, by_id) for a in spec.get("arrows", [])),
    ]
    return tag(
        "svg",
        "".join(body),
        xmlns="http://www.w3.org/2000/svg",
        width=w,
        height=h,
        viewBox=f"0 0 {w} {h}",
        role="img",
    )


def main(argv: Sequence[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    theme = None
    if "--theme" in args:
        i = args.index("--theme")
        theme = args[i + 1] if i + 1 < len(args) else ""
        del args[i : i + 2]
    if len(args) != 2 or theme not in (None, *THEMES):
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    try:
        spec = json.loads(Path(args[0]).read_text(encoding="utf-8"))
        svgs = {name: render(spec, name) for name in ([theme] if theme else THEMES)}
    except (OSError, json.JSONDecodeError, SpecError) as error:
        sys.exit(f"{args[0]}: {error}")
    out = Path(args[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    targets = (
        {theme: out}
        if theme
        else {"light": out, "dark": out.with_name(f"{out.stem}-dark{out.suffix}")}
    )
    for name, path in targets.items():
        path.write_text(svgs[name], encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
