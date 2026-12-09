# Failure modes: whiteboard

Behaviour of `scripts/build_whiteboard.py` and its page, as built; each row was reproduced or read from the
script.

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Value retyped, not captured | Panel shows `9.05k` or dollars while the log prints `9050` cents | Spec written from memory or tidied for the page | Copy panel text from the capture log; keep units the log prints | For each `panels[].text`, find its numbers in the log: `python3 -c` over the spec, `grep -F` each number in `capture.log` |
| Step lights nothing | Reader loses which part acts | `highlight` omitted; the builder accepts it | Every step that names an actor highlights its node | `python3 -c "import json,sys;print([s['title'] for s in json.load(open(sys.argv[1]))['steps'] if not s.get('highlight')])" SPEC.json` prints `[]` or only intro steps |
| Node without an id, or a duplicate id | `ValueError: every node needs an id` or `duplicate node id`, exit 1 | `validate()` rejects both (a duplicate would otherwise leave the second box never lit, since the page finds boxes with `getElementById`) | Unique, non-empty `id` per node | Build exit code |
| Autoplay faster than the reading | Play moves on before a long step is read | Dwell is fixed at 1800 ms in the page script; the spec cannot set it | Keep step text and panels short; compare with the project's named autoplay dwell and report a gap | `grep -o '}, [0-9]*);' OUT.html` shows `}, 1800);` |
| Spacing off the 4-point grid | `unslop-design` spacing check fails on the page | Built-in CSS uses `.35rem`, `.4rem`, `.3rem .9rem`, `.6rem`, `.7rem` (5.6, 6.4, 4.8/14.4, 9.6, 11.2 px at 16 px root) | Use the page for runs and reviews; report the gap rather than patch `OUT.html`, which the next build overwrites | `grep -o '\.[0-9]*rem' OUT.html` lists every rem value |
| Project tokens ignored | Accent and greys differ from the design file | Colours are fixed in the script's `:root` block (`--accent:#0969da` light, `#58a6ff` dark) | Same as above; name the differing tokens in the report | `grep -o 'accent:#[0-9a-f]*' OUT.html` against the design file's accent |
| Clock differs from the project's | Node highlight changes in 150 ms, not the project's state-change clock | `transition:background .15s,border-color .15s` in the script | Report the gap with both numbers | `grep -o 'transition:[^;]*' OUT.html` |
| Phone layout never looked at | Node row wraps at 390 and an arrow glyph starts a line | `render_png.py` has a fixed 1400 x 1000 viewport; `#flow` is `flex-wrap: wrap` | Look at 390 x 844 through `verify-ui` | Screenshot at 390 wide; count `.node` rows by `offsetTop` |
| Dark checked only by attribute | Dark PNG fine, reader's dark different | `--theme dark` sets `data-theme`; readers get dark from `prefers-color-scheme`; both blocks must stay equal | Keep the two dark token blocks identical when reviewing a script change | Diff the `@media (prefers-color-scheme: dark)` and `:root[data-theme="dark"]` blocks in `OUT.html` |
| Output folder missing | `FileNotFoundError` traceback | `main()` writes with `Path.write_text`, no parent creation | `mkdir -p` the output folder | Exit code 1 |
| `<` in a value breaks the page | Script tag closes early, page blank | Handled: the builder escapes every `<` in the embedded JSON as `\u003c` | Do not post-process `OUT.html` with tools that unescape it | `grep -o '</script>' OUT.html` prints exactly two lines for any spec |
