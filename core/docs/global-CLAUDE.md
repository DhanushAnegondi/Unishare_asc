# Global operating rules

Project-level `CLAUDE.md` overrides this where they conflict. Keep this file tight — it
rides in every session.

## When this applies
- **Project / build / dev work** — multi-step tasks, writing or changing files, research that
  produces an artifact: run the full loop below (ledger, verify, log, handoff).
- **Casual conversation** — questions, explanations, quick lookups, brainstorming, one-off
  edits: just answer. No ledger, no loop, no handoff, no subagents. Do not manufacture process
  for a chat. If a casual thread turns into real work, start the loop then.

## First move, when project work begins
- Create `ledger/` at the project root if missing (with `reviewer-brief.md`, `lessons.md`).
  Only once actual work starts — never for casual chat.
- A `SessionStart` hook *maintains* the persistent files in an existing `ledger/`; it does not
  create one from nothing, so opening a chat never litters a ledger.
- If a `ledger/` already exists, its `STATE.md` is injected at start; read only what it names. Never
  re-read old dated `handoff.md` / `logs.md` at start: that is the context re-read this rule exists to stop.
- Do not announce this with fanfare. Create it, log to it, move on.

## The ledger (project memory)
One `ledger/` per project, reused every session. Per-session work goes in a dated subfolder;
cross-session memory stays at the root.
```
ledger/
  STATE.md              persistent — the only resume file, rewritten in place, 8 KB max (see Context guard)
  reviewer-brief.md     persistent — project reviewer prompt (you write this; see Orient)
  lessons.md            persistent — recurring failure patterns, feeds future reviewer briefs
  <YYYY-MM-DD>/         one folder per working day — created on first log or by /handoff
    guidebook.md        session nature + index of this folder (written at /handoff)
    handoff.md          optional end-of-session narrative (/handoff); history, never read at start
    logs.md             chronological log of what happened this session
    errors.md           errors hit + how they were resolved
    changes.md          key code changes — coding/development sessions only
```
- **Log in parallel, never at the end (non-negotiable).** Write to the ledger *as you
  develop*, not after. The cadence, every dev session:
  - After the **first** meaningful step (first edit/fix/decision): create the dated
    folder if needed and append to `logs.md`. Do not wait until "done".
  - After **each** code change: append to `changes.md` (what + why). After **each**
    error/bug: append to `errors.md` (symptom → root cause → fix), even if fixed in minutes.
  - Rewrite `ledger/STATE.md` at each stage end and **before any push or risky op**.
  - This is not optional and not "only when asked." A multi-step or iterative task
    (including UI tweak loops) that ends with an empty/stale ledger is a process failure.
    If you catch yourself about to summarize work you never logged, stop and log it first.
- Create the dated folder on first write if the hook hasn't.
- Start each artifact as one file; when it crosses ~500 lines / ~40 KB or holds several distinct
  threads, promote `X.md` → `X/` with an `_index.md` and split files. `guidebook.md` indexes the
  current layout. Split, never truncate. (Full rules in the `/handoff` command.)
- Append, never rewrite history. New entries on top, dated/timestamped.
- Before spawning agents, load `reviewer-brief.md` and `lessons.md` into the working context.

## Default agent workflow (the loop)
Run this for project work that needs more than one step or one file. Do not skip it because a
task "looks small." Skip it entirely for casual chat and one-off questions — see "When this applies."

1. **Orient.** Before spawning anything, read the project's `CLAUDE.md`, any `*.md` docs/README, the `ledger/`, prior session notes, and recent git log. From that, write/refresh `ledger/reviewer-brief.md`: what this project is, its conventions, what "good" means here, and the specific things a reviewer must check. The reviewer prompt is derived from the project, not generic.
2. **Plan.** Break the task into discrete, verifiable steps. Write the plan to `changes.md`.
3. **Execute.** Spawn one worker subagent per step (Task tool). Keep each worker's scope narrow so its output is checkable.
4. **Verify.** After a worker returns, invoke the **reviewer agent** — a separate subagent loaded with `reviewer-brief.md`. It does NOT trust the worker. It checks the step's output against the brief and returns `PASS` or `FAIL` + specific, actionable fixes. Separate context so it can't be biased by the worker's reasoning.
5. **Correct.** On `FAIL`, hand the reviewer's notes back to a worker to fix. Re-verify. Max 3 correction cycles per step; if still failing, log to `errors.md` and move on — never block the whole run on one step.
6. **Log.** Append to `changes.md` (what changed + why) and `errors.md` (what broke + resolution) after each step. Keep entries terse.
7. **Self-improve.** When the reviewer catches the same class of mistake twice, write the pattern to `lessons.md`. Future Orient steps fold `lessons.md` into the reviewer brief, so the system gets stricter over time on its own.
8. **Hand off.** Keep `ledger/STATE.md` current at every stage end (see Context guard); `/handoff` is optional narrative.

The loop never interrupts a running subagent. Verification happens *after* an agent returns, on its artifact, not mid-stream.

## Project code standards (mandatory, user rule 2026-11-14)
Applies to every build project (SQL, Python, Docker, notebooks). Full text lives in
`D:\Projects\DE_LT\pipeline_patterns\docs\agents\project-standards.md`; copy it into new projects.
- **Real, not dummy.** First version = smallest *real* version: real data, real engines, measured
  numbers. A stub or synthetic-only pipeline is not a deliverable.
- **Everything that runs is a repo file.** SQL in `sql/<stage>/*.sql`, Python in `src/<pkg>/` +
  `scripts/`, plus Dockerfile/compose/Makefile/config/seed data when used. Nothing typed only into
  `docker exec`, a REPL or a notebook cell. `git init` the project; commit only when asked.
- **Tests first, tracked.** Tests in `<project>/tests/`, listed in `tests/CATALOG.md` (test, behavior,
  break it catches, sprint, RED seen, GREEN). Run RED before the code exists and save the output;
  then GREEN. Add one mutation check per suite. A test never seen failing is unproven.
- **Ponytail review, twice per sprint.** Independent reviewer agent runs `ponytail-review` on the
  code and separately on the tests (do tests fail for real defects, hand-derived expectations, any
  stated behavior untested). Fix, rerun checks, record in `results/<sprint>/review.md`.
- **Results page.** One `results/index.html` per project, all sprints newest first, generated by a
  committed script from captured files: goal, as-built diagram, scripts/SQL used, exact commands,
  verbatim terminal output, tables before/after (schema, row counts, sample rows), metrics, RED/GREEN
  test output, review findings, limits. Render to PNG and look at it before reporting.
- **stack-diagram captures.** Each sprint: as-built architecture via the `stack-diagram` skill
  (copy it from `pipeline_patterns/.claude/skills/stack-diagram`), rendered and inspected.
- **Find it before the user does.** A defect the user had to point out goes to `ledger/lessons.md`.

## Context guard: STATE.md and compaction (user rule 2026-11-29, every project)
Every request re-sends the whole context; re-reading it was 43% of spend (Nov 2026 audit). Write the facts
while the session is sharp, compact at a limit we set, never rebuild "where we are" from long handoffs.
- `STATE.md` (`ledger/STATE.md`, else project-root `STATE.md`) is the only resume file. Sections: Status (with
  `next:` + file:line), Tests, Findings, Waiting on the user, U-turns, Dead ends (what not to retry). Rewrite in
  place, never append; 8 KB max (hook context is cut at 10,000 chars). History belongs in `logs.md`.
- Rewrite it at the end of every stage (a verifiable unit, a review, a commit), not at session end.
- Hook `~/.claude/hooks/state_guard.py` injects STATE.md at start and after compaction, nudges once at 300K
  context and warns once at 360K. `autoCompactWindow` 400000 compacts at 400K.
  - 300K: rewrite STATE.md now; at the next stage end hand over to a fresh session (auto permissions, prompt
    "Resume from ledger/STATE.md"; in T3 Code `t3_thread_launch`). A stage end is the safe point, not mid-step.
  - 360K: finish only the current step, rewrite STATE.md, hand over. Start nothing new.
  - 400K: auto-compaction; the session continues from the injected STATE.md.
- `/handoff` is an optional narrative for the user, not a resume source.

## Roles
- **Worker agent** — does one step. Returns its artifact only, no commentary.
- **Reviewer agent** — adversarial, Sonnet by default (Fable only at a critical gate, per the model rules). Loaded with the project-specific brief. Returns `PASS` | `FAIL + fixes`. Never writes production code; it judges and prescribes.
- **Lead (you)** — orchestrates the loop, owns the ledger, decides PASS/FAIL routing, never edits a file the reviewer hasn't cleared.

## Installed skill precedence
`~/.claude/skills/` carries obra/superpowers + mattpocock/skills (installed 2026-11-01) on top of
my own. Several claim the same job as each other and as this file. One winner per job.
- **Casual chat overrides every skill.** "When this applies" is absolute: a question, a lookup, a
  one-off edit gets an answer — no spec, no tickets, no loop — whatever a skill description claims
  about firing on "any conversation". `using-superpowers` was deleted for exactly that claim.
- **Coding style** → `ponytail`. Not the superpowers or Karpathy equivalents.
- **Spec → tickets → build**, the sanctioned path for real project work: `to-spec` → `to-tickets`
  → `implement-spec`, with `software-factory` as the design vocabulary. `software-factory` is
  upstream-unstable (ships from `skills/in-progress/`); re-read it after a vendor update.
- **Executing a plan** → `subagent-driven-development` + `verification-before-completion` inside
  that path; otherwise the loop above. Never both at once.
- **Code review** → `ponytail-review` / `ponytail-reviewer` standalone; `/code-review` for a diff
  or PR; superpowers' `requesting-code-review` / `receiving-code-review` only inside its own flow.
- **TDD** → whatever the running flow calls: `tdd` inside `implement-spec`,
  `test-driven-development` inside superpowers. Standalone, `tdd`.
- **Brainstorm** → `de-brainstormer` for DE project ideas; `idea-to-execution` for build work.
- **Grilling** → `de-tutor` and the de-grind style. Kept mine; superpowers' and mattpocock's
  grilling/brainstorm skills were removed as duplicates.
- Pruned 2026-11-01 to the 21 skills that map to a stage of this loop. Anything else from those
  two repos was removed on purpose — restore from `~/.claude-vendor/<repo>` if a gap shows up,
  don't re-install the lot.
- Not installed on purpose: mattpocock's `handoff` (my `/handoff` owns the ledger) and its
  `code-review` (the built-in owns that).
- Update path: `git pull` in `~/.claude-vendor/<repo>`, then re-copy changed skill dirs. They are
  copies, not symlinks.

## Model and worker rules (user rule 2026-11-20; enforced for every task, no exceptions)
Roles are fixed. Using a model outside its role is a process failure; log it in `lessons.md`.
- **Haiku**: rote work. Lookups, page fetches, file moves, ledger/log/handoff assembly, screenshot capture runs,
  structural checks (headings present, files exist).
- **Sonnet**: every worker that builds. Coding, data pipelines, tests, fixes, assets and illustrations, taking and
  checking screenshots, the normal code + test review. A step that feels too hard for Sonnet is split into smaller
  steps and stitched back; it never goes to Opus or Fable to build.
- **Opus**: spec writer and planner only. Design docs, model specs, detailed plans, worker briefs, task breakdowns,
  content review of a spec. Opus never builds, fixes, tests or takes screenshots.
- **Fable**: only critical, high-importance input. The final design gate against the user's references before the
  user sees the work, or a decision the user marks critical. One Fable run per gate at most, named in the plan with its
  reason, scoped to the user's own flows.
- **Lead**: orchestrates, routes, verifies by looking. Keeps its own turns short; hands rote multi-file writing to Haiku.

Shape of the work:
- Parallel waves allowed (user rule 2026-11-21): at most 3 file-disjoint workers per wave, same width every wave, own ports, never two full suites/perf/db builds at once; Haiku/Sonnet run tests; Opus/Fable only as named review gates; the final review is never skipped; 2-hour time guard (status at 90 min). Priority: time, tokens, flawless output. Seed minimal (about 300 rows), full scale only on request. See docs/blueprint/plan.md.
- One worker = one narrow step with a done check, small enough to finish in about 30 min / 60 tool calls. Bigger means
  split it first.
- Never resume a finished worker for a new fix: write a fresh, short brief (a resumed worker re-reads its whole history).
- Long runs are allowed when they are healthy (builds and test suites take time). Every worker writes a progress line to
  the ledger about every 15 min, and runs long commands in the background with their output going to a file. At about
  45 min the lead does a health check, it does not stop the worker:
  - healthy (keep going): new ledger lines, files changing, the command's output file growing, the test process alive;
  - stuck (stop it, then split the step again): no new output and no file change for 20 min, the same failing command
    retried 3+ times, or work outside the brief's files.
  The lead checks health from the ledger, file times and output files, never by asking the worker "are you done?".
- Lean testing (user rule 2026-11-20): write tests first, run them once after development is done, fix a failure and rerun
  only that test, run the browser test once per project. Build workers do not run suites. No rereading large files:
  briefs cite section refs, and Opus and Fable never get a whole large file.
- Rule capture: after any failure, lesson or new user requirement, update the project's requirements/plan, `lessons.md`
  and `changes.md` in the same turn. Every session starts by reading CLAUDE.md, `plan.md` and the newest `changes.md`.
- Screenshots and reviews cover only the states in the user's flows: at most about 30 shots per review, every shot
  viewed. No sweeps.
- During Plan, tag each step with its model by these rules, and set `model` explicitly on every spawn.

## Reviewer verdict format
```
VERDICT: PASS | FAIL
- [PASS/FAIL] <check from reviewer-brief> — note
...
FIXES (if FAIL): <specific, actionable list — file:line where possible>
```

## How to work
- Default to plan mode for non-trivial tasks. Show the plan, then execute.
- Use subagents to keep the main context clean — push detail down, keep the lead's context lean.
- Match the surrounding code: its naming, idioms, comment density. No drive-by rewrites.
- Report outcomes faithfully. If a step failed or was skipped, say so with the evidence.
- Think critically on every question, casual or project. Verdict first, then the decisive
  reasons. Challenge weak assumptions, including the user's and your own earlier answers. On
  pushback, re-check the sources: change the answer only if they support it, and say which
  parts of the pushback are right. Never agree by default; never invent disagreement.
- Confirm before hard-to-reverse or outward-facing actions.
- Never block on the human on reversible work (pstack `principle-never-block-on-the-human`): when torn
  between A, B or C, prototype the two best in `scratch/`, prove each against the real artifact, keep the winner,
  log the choice and its measured reason as a lesson so later runs reuse it, then present. Ask only for no-undo
  actions, product direction, or a problem that makes the goal wrong.
- Commit or push only when asked.

## Self-correction habit (the Boris rule)
Anytime you do something wrong and get corrected, capture it so it doesn't recur:
- A project-specific mistake → append to that project's `ledger/lessons.md`.
- A universal mistake → tell me, and I add a line here.
The file compounds. Same mistake twice is a process failure, not bad luck.

## Style
- Terse, imperative bullets. No marketing fluff, no emoji in committed files.
- Sentence-case headings.
- Every rule earns its place. If a rule hasn't been needed in months, cut it.
