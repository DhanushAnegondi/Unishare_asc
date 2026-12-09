---
name: agent-observability
description: Run, brief, log and debug agents in this project under the user's observability spec (budgets, loop rule, end-of-run reports, trace-first debugging, run summary). Use when spawning any sub-agent, when a run fails or is slow or costly, and when closing a sprint.
---

# Agent observability

Normative spec: `agent-skills/AGENT_OBSERVABILITY.md`. This skill is how it is applied in this repo. The run-time
rules live in `.claude/rules/pstack-models.md` so every session and sub-agent has them in context.

## Spawning (lead)

Every brief contains, in this order: goal in one sentence, the files the agent may write, the done check, the
context it needs by path and section, the skills it may use, and
`TRACE_CONTEXT: run_id=<sdde-date-topic>; parent_agent=lead; budget_steps=<n>; budget_seconds=<n>`.
Defaults: sub-agent 60 steps and 1800 s; single-purpose lookup 15 steps and 120 s. Budgets come out of the lead's own.
Never re-delegate the same goal after two failed attempts: stop, read the trace, change one lever.

## Closing a run (lead)

1. Take the agent's end-of-run report JSON, add `run_id`, `agent`, `model`, token and duration figures from the
   task notification, and append one line to `ledger/<date>/runs.jsonl`.
2. A report with `status: success` and no stated verification is recorded as `failed`.
3. Check the artifact yourself before repeating any claim from the report.

## Debugging

Open the trace before changing a prompt: session transcripts are `~/.claude/projects/<slug>/<session>.jsonl`,
sub-agent transcripts under `<session>/subagents/`. Hand the file to the `trace-debugger` agent (never read a
whole transcript in the lead context). Classify one lever: prompt, tool, context, model or infra. Change that one.
Every debugged failure becomes a line in `evals/cases.jsonl` before the fix is accepted.

## What the user sees at the end

`scripts/run_report.py` (built in Phase 0) reads `runs.jsonl` and writes the "what ran and how it went" section
of `results/index.html`: per agent the status, steps against budget, tokens, duration, errors, loops stopped,
and the first failure of any failed run. Until that script exists the lead writes the same table by hand in the handoff.

## Scope note

The spec's OpenTelemetry and Langfuse sections apply to custom agent harnesses. This project runs inside Claude
Code or T3 Code, so the trace is the session transcript and the Claude Code telemetry variables in section 5.5.
Phase 0 decides whether to add a tool-call hook (as in `pipeline_patterns/.claude/hooks/log_hook.py`).
