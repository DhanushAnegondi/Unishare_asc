"""Turn a JSON spec of steps into one self-contained interactive HTML whiteboard.

    python build_whiteboard.py SPEC.json OUT.html

Spec: {"title", "intro"?, "nodes": [{"id", "label"}], "steps": [{"title", "text", "highlight",
"code", "panels": [{"label", "text"}]}]}. Standard library only.
"""

import json
import sys
from pathlib import Path

CSS = """
:root { --bg:#fff; --fg:#1b1f24; --muted:#57606a; --line:#d0d7de; --card:#f6f8fa; --accent:#0969da;
  --on:#ddf4ff; --on-line:#0969da; }
@media (prefers-color-scheme: dark) { :root { --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1;
  --line:#30363d; --card:#161b22; --accent:#58a6ff; --on:#10284a; --on-line:#58a6ff; } }
:root[data-theme="dark"] { --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1;
  --line:#30363d; --card:#161b22; --accent:#58a6ff; --on:#10284a; --on-line:#58a6ff; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
  font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif; }
main { max-width:60rem; margin:0 auto; padding:1.25rem 1rem 3rem; }
h1 { font-size:1.4rem; margin:0 0 .25rem; }
.intro { color:var(--muted); margin:0 0 1rem; }
#flow { display:flex; flex-wrap:wrap; align-items:center; gap:.4rem; margin:1rem 0; }
.node { border:2px solid var(--line); border-radius:8px; padding:.35rem .75rem;
  background:var(--card);
  color:var(--muted); transition:background .15s,border-color .15s; }
.node.on { background:var(--on); border-color:var(--on-line); color:var(--fg); font-weight:600; }
.arrow { color:var(--muted); }
#stage { background:var(--card); border:1px solid var(--line); border-radius:8px;
  padding:1rem 1.25rem; }
#step-title { margin:0 0 .25rem; font-size:1.15rem; }
#text { margin:0 0 .75rem; }
pre { font:13px/1.45 ui-monospace,SFMono-Regular,Consolas,monospace; background:var(--bg);
  border:1px solid var(--line); border-radius:6px; padding:.6rem .75rem; margin:.5rem 0;
  white-space:pre-wrap; overflow-wrap:anywhere; }
#panels { display:grid; grid-template-columns:repeat(auto-fit,minmax(15rem,1fr)); gap:.6rem;
  margin-top:.75rem; }
.panel { background:var(--bg); border:1px solid var(--line); border-radius:6px;
  padding:.5rem .7rem; }
.panel b { display:block; color:var(--muted); font-size:12px; text-transform:uppercase;
  letter-spacing:.04em; }
.panel span { font:13px ui-monospace,Consolas,monospace; overflow-wrap:anywhere; }
#controls { display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; margin-top:1rem; }
button { font:inherit; color:var(--fg); background:var(--card); border:1px solid var(--line);
  border-radius:6px; padding:.3rem .9rem; cursor:pointer; }
button:hover { border-color:var(--accent); }
button:focus-visible { outline:2px solid var(--accent); outline-offset:2px; }
#counter { color:var(--muted); margin-left:auto; font-variant-numeric:tabular-nums; }
"""

JS = """
const spec = JSON.parse(document.getElementById("spec").textContent);
const $ = (id) => document.getElementById(id);
const last = spec.steps.length - 1;
let i = 0, timer = null;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}
spec.nodes.forEach((n, k) => {
  if (k) $("flow").append(el("span", "arrow", "\\u2192"));
  const box = el("span", "node", n.label);
  box.id = "node-" + n.id;
  $("flow").append(box);
});

function show() {
  const s = spec.steps[i];
  spec.nodes.forEach((n) => $("node-" + n.id).classList.toggle("on", n.id === s.highlight));
  $("step-title").textContent = s.title;
  $("text").textContent = s.text || "";
  $("code").textContent = s.code || "";
  $("code").hidden = !s.code;
  $("panels").replaceChildren(...(s.panels || []).map((p) => {
    const d = el("div", "panel");
    d.append(el("b", "", p.label), el("span", "", p.text));
    return d;
  }));
  $("counter").textContent = (i + 1) + " / " + spec.steps.length;
}
function go(k) { i = Math.max(0, Math.min(last, k)); show(); }
function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
function play() {
  if (timer) return stop();
  if (i === last) go(0);
  $("play").textContent = "Pause";
  timer = setInterval(() => { if (i >= last) stop(); else go(i + 1); }, 1800);
}
$("next").onclick = () => { stop(); go(i + 1); };
$("back").onclick = () => { stop(); go(i - 1); };
$("reset").onclick = () => { stop(); go(0); };
$("play").onclick = play;
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") { stop(); go(i + 1); }
  else if (e.key === "ArrowLeft") { stop(); go(i - 1); }
});
show();
"""


def validate(spec: dict) -> None:
    if not spec.get("steps"):
        raise ValueError("spec needs at least one entry in steps")
    ids: set = set()
    for n in spec.get("nodes", []):
        if not isinstance(n, dict) or not n.get("id"):
            raise ValueError(f"every node needs an id, got {n!r}")
        if n["id"] in ids:
            raise ValueError(f"duplicate node id {n['id']!r}")
        ids.add(n["id"])
    for step in spec["steps"]:
        if step.get("highlight") not in ids | {None}:
            raise ValueError(
                f"step {step.get('title')!r} highlights unknown node {step['highlight']!r}"
            )


def build(spec: dict) -> str:
    validate(spec)
    # every "<" escaped, so no value can close the script tag or open an HTML comment
    data = json.dumps({"nodes": [], **spec}, ensure_ascii=False).replace("<", "\\u003c")
    title = spec.get("title", "Whiteboard").replace("&", "&amp;").replace("<", "&lt;")
    intro = spec.get("intro", "").replace("&", "&amp;").replace("<", "&lt;")
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{title}</title><style>{CSS}</style></head><body><main>"
        f'<h1>{title}</h1><p class="intro">{intro}</p><div id="flow"></div>'
        '<div id="stage"><h2 id="step-title"></h2><p id="text"></p><pre id="code"></pre>'
        '<div id="panels"></div>'
        '<div id="controls"><button id="back">Back</button><button id="next">Next</button>'
        '<button id="play">Play</button><button id="reset">Reset</button>'
        '<span id="counter"></span></div></div></main>'
        f'<script type="application/json" id="spec">{data}</script><script>{JS}</script>'
        "</body></html>\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    Path(argv[1]).write_text(build(spec), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
