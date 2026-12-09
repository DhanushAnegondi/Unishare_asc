---
name: run-trace
description: "Read a session transcript, subagents and agent trace: which skills, agents and hooks ran and what failed. Use after a long or failed run, before blaming a skill."
---
# Run trace

A transcript records what really ran. This reads it, so a skill, agent or hook is judged on evidence, not on what its description promises.

```bash
node "${CLAUDE_SKILL_DIR}/scripts/trace.js" ~/.claude/projects/<slug>/<session-id>.jsonl
node "${CLAUDE_SKILL_DIR}/scripts/trace.js" <session.jsonl> --json
```

Subagent transcripts are read from the sibling `<session-id>/subagents/` folder when it exists. The newest `.jsonl` in the project's folder is the current or latest session.

## Reading the report

- **Wall time, cost, tokens**: first to last timestamp; cost and tokens only when the transcript has them.
- **Tool calls**: main against subagents, by tool. A run that did all its work in the main thread never used its agents.
- **Skills**: `Skill` calls, and `read:<folder>` for a `SKILL.md` read by hand.
- **Agents spawned**: the type of each agent started, with the model string the transcript recorded. Compare with the agent trace below.
- **Hooks and hook blocks**: results by hook name; a block is a stop hook that prevented continuation or a hook that returned a block or ask decision.
- **Failed tool calls**: by tool. A cluster on one tool points at a missing permission, path or dependency.
- **Repeated identical calls**: same tool, same input, twice or more, with the transcript it came from.

## What to do with it

1. A repeated identical call means the loop had no exit: add a cap or an "if the same result twice, stop and re-read the premise" rule where that loop is defined.
2. A hook that never blocked in many runs is unproven: write the case that should trip it, run the case, and remove the hook if it does not.
3. An agent never spawned for the work in its trigger has a description that does not match how the work is phrased: rewrite its description, not the body.
4. A skill never called and never read is dead weight in every session's listing: shorten it, merge it or delete it.
5. Compare two runs of the same task by running the script on each and reading the sections side by side.
6. An agent over 60 tool calls had a brief too wide: split the step and give each part a done check.
7. The same agent started 3 or more times for the same reason did not get what it needed: stop, read its transcript, change one thing (brief, tool or context), and do not start it a fourth time.
8. An agent with no status ended without reporting: treat its work as unverified and read its transcript. Status `async_launched` is a background start with no end row: the agent is still running or was lost, so read its output file. Status `stopped` means the agent stopped, not that its task is done: read what it did.

## The agent trace

The core hooks append lines to `<project>/.agent-brain/agent-trace.jsonl`, in a project that already has `.agent-brain` or a `STATE.md`: one when an Agent call returns, and one `end` row when any subagent stops (the `SubagentStop` event). A background agent's first row is `async_launched` with no numbers; its end row adds them. The hook writes it, so no agent has to report on itself. Fields: `ts`, `session_id`, `agent_id` (joins the two rows), `agent`, `why` (the start description), `brief_chars` (the prompt length, never the prompt), `status`, `tool_calls`, `tokens`, `duration_ms`, `did` (the first 300 characters of the final answer). The end row has no `why` or `brief_chars`; its `event` is `end`, its `status` is `stopped`, and its calls, tokens (last turn) and duration are read from the agent's own transcript. A field a row lacks is `null`.

```bash
node "${CLAUDE_SKILL_DIR}/scripts/trace.js" --agents [project-folder] [--json]
```

It joins the rows of one `agent_id` and prints one table line per agent (agent, why, calls, tokens, minutes, status, what it did) and four checks: an agent over 60 tool calls, the same agent started 3 or more times for the same reason, an agent that ended without a status, and background launches with no end row. Read it after a run, and before blaming a skill: the table shows which agents ran and why, so a skill that "did nothing" can be told from an agent that was never started. Steps 6 to 8 say what each check means.

To read the same rows as a page, run `node "${CLAUDE_SKILL_DIR}/scripts/view.js" [project-folder] [--out file.html] [--live results.json]` (it fills `scripts/view.template.html`) and open the file it prints: a scene of the lead and its agents, a replay slider, a table, and a pass grid when a live results file exists (`scratch/solid/live/results.json` is read when present).

To watch a session while it runs, run `node "${CLAUDE_SKILL_DIR}/scripts/live.js" [session.jsonl | project-folder] [--port N] [--out file.html]` (it fills `scripts/live.template.html`) and open the printed 127.0.0.1 URL: who spawned whom, each brief and handoff, a timeline and each agent's recent tool calls, refreshed every 2 seconds from the session transcript. `--out` writes a static snapshot instead.

## Checklist

- [ ] The transcript is the right session, and its `subagents` folder sits beside it
- [ ] The agent table read after the run: each agent, why it was started and what it did match the plan
- [ ] The four agent checks (over 60 calls, same agent and reason 3 or more times, no status, background launch with no end) each judged, not skipped
- [ ] Each section read against the transcript when it says `none`
- [ ] Every repeated call judged with the calls around it, not by count alone
- [ ] One change per finding: a cap, a hook case, a description or a deletion

The script reads one transcript format (Claude Code 2.x JSONL). A field it does not know is ignored, so a section reading `none` may mean the format changed: open the transcript and check before drawing a conclusion.

Read the [worked example](references/worked-example.md) for a real run, and the [failure modes](references/failure-modes.md) before trusting a section.
