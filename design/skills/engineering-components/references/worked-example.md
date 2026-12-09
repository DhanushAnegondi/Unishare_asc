# Worked example: first visual work in a new project

## Input situation

A new repository for a team docs site about a streaming pipeline. No `DESIGN.md`, no taste folder. The request:
"An architecture diagram of the ingest path (Kafka, Flink, Iceberg tables on S3, Trino), a walkthrough of the
nightly compaction gate from last night's run, and menu icons for the six topics."

## 1. Design file first (First time in a project, step 1)

```bash
ls DESIGN.md docs/DESIGN.md taste/ 2>/dev/null    # nothing: create DESIGN.md
grep '^- ' references/requests.md | grep -vc '\[project\]'   # 80 universal rules of 108
```

Copy the untagged rules only; the 28 `[project]` lines belong to the data-engineering teaching site. Where a
line is marked "Reversal", copy the winning rule, not the one it replaced (light first, not dark first;
agent-browser first, not Firecrawl first; no "not captured" lines on pages).

Ask the user exactly the four things the rules cannot decide, in one message:

```text
Before the first component: 1) accent colour, 2) typeface for titles and prose (monospace stays for system
output), 3) tone of the copy, 4) who reads the site (on-call engineers, new joiners, reviewers?).
```

`DESIGN.md` as created (excerpt):

```markdown
# Design

Accent: <user answer>. Type: <user answer> + monospace for system output. Tone: <user answer>. Reader: <user answer>.

## Standing preferences
(none recorded yet; taste-keeper appends the user's words here, dated)

## Universal rules (from engineering-components requests.md, 2026-11-25 to 11-27)
- Connectors are threads: one soft curve, small solid heads in the wire colour, label beside its own line.
- Official colour logo for every named product; one curated colour icon per generic role; no grey boxes.
- Light first, approved, then dark. Each component on its own lab route before a page uses it.
- Motion only on a state change or input; named clocks (state 260 ms, choice 700 ms, travel 950 ms); reduced
  motion: state changes, nothing travels.
- No provenance or disclaimer lines; a small "simulated" label where rows are not from a run.
- Slop budget 2 of 20 tells per page; first-five-minutes audit 16 of 20 before a page is shown.

## Decisions
(newest first; each with the agent default and at least two other options)
```

## 2. Route each job (Which skill does the job)

| Job | Skill | Why not the neighbour |
|---|---|---|
| Ingest path with Kafka, Flink, Iceberg, S3, Trino | `stack-diagram` | Named products need official logos; `block-diagram` draws boxes without logos. S3 goes in AWS's own area with `s3:aws/s3`. |
| Compaction gate, last night's run | `whiteboard` | A run stepped through with captured commands and outputs; `archify` draws the workflow, not one run's values. |
| Six menu icons | `topic-icons` | Product topics get the product mark; concept topics get one line glyph each, none shared. |

## 3. One decision written out (Rules that apply everywhere: weigh two alternatives)

```markdown
### 2026-11-28 Connector style on the ingest diagram
Situation: stack-diagram's template draws orthogonal arrows.
A (agent default): keep the template's orthogonal arrows.
B: one cubic thread per edge, k = (x1 - x0) / 2, 1.5 px, small solid head on the end tangent.
C: straight diagonal lines.
Chosen: B. Why: requests.md Diagrams, "smooth threads ... never blunt straight or right-angle runs" (2026-11-26).
Rejected: A and C are the blunt runs the user corrected twice. Timeless or fashion: timeless.
Laws: similarity (one edge style). Check: 4x crop of every joint at 1440 and 390. Status: proposed.
```

Note the clash it settles: the static view keeps "orthogonal arrows in that style" (how-we-built, static view);
the interactive board uses threads. Both facts stay in sync between the two views.

## 4. Build order

1. Ingest diagram on `/lab/ingest-diagram`, light; PNG at 1440 and 390; user approves; then dark.
2. Gate walkthrough built from a captured log; PNG read; `verify-ui` at 390 because the renderer is desk width only.
3. Icon sheet at 16 and 32 px, rest and hover, one PNG.
4. Only then the topic page composes the three. `unslop-design` and `first-five-minutes-audit` run on the page.

Checked: ran the two `grep` counts above against `references/requests.md` (108 rules, 80 untagged). The DESIGN.md
and decision block are templates filled for this example; nothing else was executed.
