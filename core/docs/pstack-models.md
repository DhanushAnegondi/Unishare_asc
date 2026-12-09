# pstack model configuration for this project. One line per role. Overrides the pstack skill defaults.
# Encodes the user's model rules (2026-11-20): Sonnet builds and reviews, Opus judges and writes prose/plans,
# Haiku does rote checks, Fable runs only when named at the final design gate. No role runs on pstack's defaults.
# `inherit-parent` is not used: the session model may be Fable, which must not build.
# defaults: 3
# budget: medium (high)
# user 2026-11-30 (overrides older lines): build on opus medium or sonnet high by task; every review on sonnet
# medium or haiku high; fable only as the final gate. No GPT or Gemini models.
feature, refactoring: sonnet high
bug-fix: sonnet high
perf-issue: sonnet high
hillclimb: sonnet high
judgment and prose: opus medium
arena runners: sonnet high, opus medium
arena cross-judge pool: sonnet medium, haiku high
swarm workers: sonnet high
interrogate reviewers: sonnet medium, haiku high
final gate: fable (one run)

## Run-time rules for every agent in this project (AGENT_OBSERVABILITY 4.1, 4.4)
- Count every tool call as a step. Self-check at 50% and 80% of the budget in your TRACE_CONTEXT: goal in one
  sentence, what the last 3 steps produced, closer or not. No progress twice: stop and report.
- Never call the same tool with the same arguments more than twice. Same tool failing 3 times in a row: stop using it.
- Never re-read a file or re-run a query whose result is already in context.
- Never write secrets or personal data into logs, reports or the ledger.
- Sub-agents return only the end-of-run report JSON (status, goal, summary, verification, steps_used, tools_used,
  errors, assumptions, open_questions, artifacts, next_step). Never claim success without stating the verification.
