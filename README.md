# Unishare_asc

One home for the Claude Code skills, agents, workflow rules, hooks and state templates that were copied into
every repo under `DE_LT/` and `AI_projects/`. A project links to it instead of carrying its own copies: edit a
skill here once and every attached project sees the change on its next session.

## Start a new project

```
python D:/Projects/Unishare_asc/tools/attach.py D:/Projects/<area>/<project> --packs core,design,de
```

Pick packs by the work: `core` always, `design` for the sprint stack diagram (core expects it), then `de` or
`ai`. Add `pstack` when wanted. Packs an attached agent depends on are added for you (core's `code-reviewer`
preloads `ponytail-review`, so `ponytail` comes with core; `docs-researcher` brings `firecrawl`). The command
prints what it linked, added and kept.

Attach in a real project folder, not under the temp directory: Claude Code does not load project instructions
from `D:\ClaudeTemp` (seen in the end-to-end check).

| Command | Does |
|---|---|
| `attach.py <project> --packs core,design,ai` | Attach, or change the packs of an attached project |
| `attach.py <project>` | Re-sync the packs already attached |
| `attach.py --sync-all` | Re-sync every attached project (run after adding a skill here) |
| `attach.py <project> --detach` | Remove the links and the CLAUDE.md block; the layer is untouched |

## What attach writes in the project

```
CLAUDE.md                    a marked block naming the packs (from the template if missing; your text is kept)
.claude/rules/uni-<pack>.md  a copy of each pack's RULES.md, refreshed by every attach and --sync-all
.claude/unishare             link to this folder
.claude/skills/<name>        one link per skill of each attached pack
.claude/agents/uni-<pack>    one link per pack's agents folder
.claude/commands/uni-<pack>  one link per pack's commands folder, when it has one
.claude/unishare.json        what is attached
.gitignore                   a marked block ignoring the links
ledger/                      STATE.md, reviewer-brief.md, lessons.md, only when missing
```

Links are Windows directory junctions (no admin rights needed). Rules are copies because Claude Code reads
`.claude/rules/` only as real files and asks for approval before an `@import` outside the project. Safety rules,
all tested: a skill or rules file the project already has under the same name is never replaced, and detach
removes links and its own rules copies only, never files behind a link. A skill also in `~/.claude/skills` is
skipped, because the global one already loads everywhere.

## Layout

```
core/      workflow for any project: delivery loop, verification, review, debugging, logging, state
  RULES.md   routing table and when to load which skill; copied into attached projects' .claude/rules/
  skills/    agents/    hooks/ (not wired, see hooks/README.md)    commands/    docs/    templates/
de/        data engineering: modeling, SQL, Python pipelines, quality, orchestration, Spark, streaming, CI/CD
ai/        LLM apps, RAG, evals, from-scratch ML, paper reproduction
design/    diagrams (stack-diagram, diagram-design, archify, block-diagram), UI, taste, motion
vendor/    upstream snapshots, opt-in: pstack 0.15.51, ponytail 5.3.3, firecrawl
tools/     attach.py, catalog.py, harvest.py, sources.json (where every item came from)
tests/     unittest suite for attach and catalog
CATALOG.md every skill and agent with its pack, model and purpose (generated)
```

## Change the layer

- Edit a skill or agent in place. Attached projects see it at once. After editing a `RULES.md`, run
  `python tools/attach.py --sync-all` to refresh the copies.
- Add a skill: create `<pack>/skills/<name>/SKILL.md` with `name` and `description`, then
  `python tools/catalog.py` (fails on a duplicate name or a missing description) and `python tools/attach.py --sync-all`.
- Refresh a vendor snapshot after updating the upstream plugin: edit its version in `tools/harvest.py`, then
  `python tools/harvest.py --apply --force <name>`.
- Tests: `python -m unittest discover tests`.

## Where each copy came from

When a skill existed in several repos, the newest curated copy won: `DE_LT/agent-brain-github` (2026-11-30) for
everything it holds, else the newest project copy. Copies that were really different forks were kept under their
own names: `ml-python-standards` and `ml-verification-gate` (ai) beside `python-standards` (de) and
`verification-gate` (core). Full map: `tools/sources.json`; reasons: `ledger/2026-12-08/changes.md`.

Not copied, on purpose:
- `~/.claude/skills` (superpowers, mattpocock, personal skills): already global, a copy would list them twice.
- de-factory agents and its `route` skill: they depend on de-factory's own charter and gate files. Use the
  de-factory plugin for that workflow.
- Project-specific agents (System Design site authors, research_papers' paper builder/reviewer/scribe): they stay
  in their projects.

Existing projects keep their own `.claude/` folders; nothing in them was changed.
