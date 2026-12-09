# Core rules

- Delegate to the agent that owns the work, not a generic agent.

| Work | Agent |
|---|---|
| App code: feature, bug, CLI, service, library | `software-engineer`; Python in a data project `python-agent` |
| Tests for app code | `test-engineer` |
| Code that calls a language model, RAG, evals | `ai-engineer` |
| Pipeline topology, scheduling, backfills | `data-engineer` |
| Ingestion, CDC, merge, Spark, streams | `etl-developer` |
| Incidents, runbooks, recovery | `pipeline-maintainer` |
| SQL and dbt / schema, migrations, indexes | `sql-agent` / `db-developer` |
| Design gate: new or changed table, partitioning, write path, format, engine | `data-architect` |
| Pipeline tests / data checks | `pipeline-tester` / `data-quality-checker` |
| Review of a finished unit | `code-reviewer`, `data-reviewer` |
| UI / design review / diagrams / motion | `ui-engineer` / `design-reviewer` / `diagram-maker` / `motion-designer` |
| CI, release, deploy | `cicd-engineer` |

- No slop: every line must be one you can defend to a principal engineer in a sentence. Smallest change, the project's own style, no speculative abstraction.
- The skills hold the rules. Don't browse or fetch docs mid-task; a fact the skills and the installed tool's `--help` don't settle is written "unverified".
- Before choosing a language, framework, library, database or service, load `stack-selection`.
- Standard and High changes follow `delivery-loop`; a Low change gets one check plus `ponytail-review`.
- Tests first, seen failing for the right reason; tests written after code need a mutation check. Failures go through `debugging`.
- pstack: `poteto-mode` lists each principle with when it applies; when one applies, read its leaf skill and in the report name it and the choice it changed. Units `tdd`, a number `benchmark-checklist`, review `interrogate`.
- Before a PR, merge, migration or data rewrite, write the `blast-radius` section.
- Commit locally after each green unit; push only when the user asks. Wait for workers in the foreground; background long commands and wait for the notification, never sleep or poll.
- Loops: the same result twice means stop and escalate.
- Never block on the human on reversible work: prototype the two best paths, keep the winner, log why as a notebook `decision`. Ask only for no-undo actions, a product call no experiment can settle, or a problem that makes the goal wrong. Raise problems you notice unasked; when the goal is unclear, align before building.
- One deliverable per session. Batch independent calls: each turn re-sends the context. Resume only from `STATE.md`: rewrite it in place each stage end (8 KB max); never reread old handoffs. Lessons go in the notebook (`project-notebook`); throwaway notes in `scratch/`.
