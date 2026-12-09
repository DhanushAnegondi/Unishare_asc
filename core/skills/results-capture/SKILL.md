---
name: results-capture
description: "Capture diagrams, tables, terminal output and screenshots as evidence with provenance. Use when results need recording."
---
# Results capture

For project code, `project-standards` rules 12-16 are mandatory: a stack-diagram as-built per sprint and a generated `results/index.html`. Otherwise the triggers are: changed topology, data model or behavior; UI or benchmark evidence; or an explicit user or sprint requirement. Documentation edits and collaboration alone need no pictures.

## Rules

1. Pick the artifact from the need: architecture or service topology gets a `stack-diagram` source and inspected render; process, lifecycle or data model gets a diagram source and inspected render; benchmark or operational result gets data, commands and a table or chart; UI behavior gets a screenshot of the real result; a documentation or control change gets the diff and check output, with no picture unless required.
2. The project's approved runtime and tooling override the examples below. Tie each source and render to the same revision (record `git rev-parse --short HEAD`).
3. Open every delivered image and read it: a successful render proves neither readable labels nor truthful topology.
4. Every number names its command, time or window, environment and units. Reuse an earlier measurement only under the policy's evidence rules. Label planned and observed content separately; an unknown value stays "unknown".
5. Write `results/<feature>/index.md` listing sources, commands, artifacts and limits when the sprint requires it or the capture has more than one artifact. Adapt the [evidence index](assets/templates/evidence-index.md).
6. A required renderer that is unavailable leaves the capture open. An inapplicable image is marked N/A with a one-line reason.
7. Publish nothing externally, gallery sharing included, without the user's explicit yes.
8. stack-diagram needs the `engineering-components` plugin and `uv`, else the capture stays open. Replace `<stack-diagram folder>` with its path:

```bash
uv run --no-project python "<stack-diagram folder>/scripts/fetch_icons.py" results/<feature>/icons postgresql "s3:aws/s3" "cron:lucide/clock"
uv run --no-project python "<stack-diagram folder>/scripts/build.py" results/<feature>/arch.src.html results/<feature>/icons results/<feature>/architecture.html --fonts "<stack-diagram folder>/assets/fonts"
uv run --no-project --with playwright==1.65.2 python "<stack-diagram folder>/scripts/render_png.py" results/<feature>/architecture.html results/<feature>/architecture.png --selector .canvas --scale 2
```

9. Follow the stack-diagram SKILL.md for layout and icon rules. `render_png.py` writes a light and a `-dark` PNG; open both.
10. When a sprint keeps `results/<feature>/progress-table.md`, each run appends one row: exact command, exit code, measured result, ticket, UTC time.
11. Re-capture whenever the source or the visual content changes. Screenshot pitfalls: [capture guidance](references/capture-provenance.md).

Good: `p95 latency 212 ms: wrk -t4 -c64 -d30s, 2026-11-28T10:02Z, local Docker, rev a1b2c3d.`
Bad: `Latency is about 200 ms.`

## Checklist

- [ ] Artifact type matches the need in rule 1
- [ ] Source and render carry the same revision; both light and dark PNGs were opened
- [ ] Every number names command, time, environment and units
- [ ] Planned and observed content are labeled separately
- [ ] Missing renderer left the capture open; N/A items carry a reason
- [ ] Nothing was published externally without a yes

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
