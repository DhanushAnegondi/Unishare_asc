---
description: Compile an end-of-session handoff into a dated folder in the project ledger
---

When the user runs `/handoff`, capture this working session into the project ledger so any
future session — human or agent — can resume cold. Adapt what you create to the nature of the
session: a coding session and a research session do not produce the same artifacts.

## Where things go
Everything lives under `ledger/` at the project root — the SAME folder every session, so the
project accumulates history over time. Each session's artifacts go in a folder named by today's
local date (`YYYY-MM-DD`):

```
ledger/
  reviewer-brief.md          persistent across sessions — project reviewer prompt
  lessons.md                 persistent across sessions — recurring failure patterns
  <YYYY-MM-DD>/              one folder per working day
    guidebook.md             nature of the session + index of this folder + what was created and why
    handoff.md               the handoff document
    logs.md                  chronological log of what happened this session
    errors.md                errors hit + how they were resolved
    changes.md               key code changes — ONLY for coding / development sessions
```

If today's dated folder already exists (you handed off earlier today, or it's the same project
later in the day), APPEND to the existing files with a new timestamped section — never wipe prior
entries.

## Steps
1. **Ensure the folder.** Compute today's local date (`YYYY-MM-DD`). Create `ledger/` and
   `ledger/<today>/` if missing.
2. **Classify the session.** From the actual conversation, decide its nature — coding/development,
   research, planning/design, writing, ops/debugging, or mixed. This decision drives what you
   create in step 4. State the classification explicitly in `guidebook.md`.
3. **Gather the material** from THIS conversation: what was done, what broke, what changed,
   decisions made, dead ends. Ground every claim in the session — do not invent.
4. **Write the dated-folder files**, creating only the ones that fit the session nature:
   - `guidebook.md` — ALWAYS. The entry point. Contains: the session's nature/classification, a
     one-paragraph "what this session was about", the key decisions, and an INDEX listing every
     other file in this folder with a one-line purpose. If you skipped a file (e.g. no `changes.md`
     because it wasn't a coding session), say so here and why.
   - `logs.md` — ALWAYS. Chronological and terse: each step attempted and its outcome, in order.
   - `errors.md` — only if any errors/failures occurred. Each entry: what broke, root cause, how it
     was resolved (or that it's still open).
   - `changes.md` — ONLY for coding/development sessions. Key code changes as `file:line — what
     changed — why`. Omit entirely otherwise (and note the omission in `guidebook.md`).
   - `handoff.md` — ALWAYS. Use the template below.
5. **Update persistent root files** (`ledger/` root, not the dated folder):
   - `STATE.md` — ALWAYS, first. Rewrite in place, 8 KB max: Status (`next:` + file:line), Tests,
     Findings, Waiting on the user, U-turns, Dead ends. This, not `handoff.md`, is what the next
     session gets (a hook injects it); `handoff.md` is the narrative for the user.
   - `lessons.md` — append any recurring failure pattern worth carrying into future sessions.
   - `reviewer-brief.md` — refresh if this session changed the project's conventions or what
     "good" means here.
6. **Report.** Print the path to `ledger/<today>/` and a 3-line TL;DR. Do not commit unless asked.

## Growth and rotation
Start small, split when it stops being scannable. Don't pre-build folders for content that fits
in a file.

- **Default:** one markdown file per artifact (`logs.md`, `errors.md`, `changes.md`).
- **Promote a file to a folder** when it crosses ~500 lines or ~40 KB, or when it clearly holds
  several distinct threads. Convert `X.md` → `X/` containing an `_index.md` plus split files named
  by a natural boundary:
  - `logs/` → split by part (`part-01.md`, `part-02.md`) in chronological order.
  - `changes/` → split by area/component (`api.md`, `ui.md`, `db.md`).
  - `errors/` → split by category (`build.md`, `runtime.md`, `data.md`).
  `_index.md` lists each split file with a one-line summary so the folder stays navigable.
- **Persistent root files** (`lessons.md`, `reviewer-brief.md`) follow the same rule: once
  `lessons.md` gets unwieldy, promote to `lessons/` split by theme with an `_index.md`.
- **`guidebook.md` is the source of truth for layout.** Whenever you split a file into a folder,
  update the guidebook index to point at the folder (and its `_index.md`) instead of the old file.
  A reader should never have to guess whether content is a file or a folder — the guidebook tells them.
- Never silently drop or truncate content to stay under a threshold. Split it; keep all of it.

## handoff.md template
```
# Handoff — <YYYY-MM-DD> (<session nature>)

## What this project is
One paragraph so a cold reader gets oriented. Pull from CLAUDE.md / docs / reviewer-brief.

## Done this session
Bullet list of completed, verified work. Reference files as path:line where useful.

## Current state
What works now, what's half-done, what's untouched. Be honest about half-done.

## Open issues / risks
Anything failing, flaky, or deferred — including unresolved items from errors.md.

## Next steps
Ordered and concrete. The first thing the next session should do.

## How to resume
Commands to run, files to read first, the ledger entries that matter, context not in the repo.

## Pointers
Links to the sibling files in this dated folder (guidebook.md, logs.md, errors.md, changes.md).
```

If `$ARGUMENTS` is provided, treat it as extra focus for the handoff (e.g. `/handoff focus on the auth refactor`).
