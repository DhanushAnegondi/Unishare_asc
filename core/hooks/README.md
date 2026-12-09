# Hooks

None of these is wired by `attach.py`. Hooks run on every tool call, so a project opts in by adding them to its
own `.claude/settings.json` (paths go through the `.claude/unishare` link).

| File | What it does | Status |
|---|---|---|
| `state_guard.py` (+ `test_state_guard.py`) | Injects `ledger/STATE.md` at session start and after compaction; nudges at 300K, warns at 360K context | Source copy of the hook already wired globally in `~/.claude/settings.json`. Do not wire it again per project: it would fire twice. |
| `agent-brain/` | agent-brain's session, gate (blocks a stop when code changed without a passing check or review), status line | Needs Node 20+. `hooks.json` uses `${CLAUDE_PLUGIN_ROOT}`; replace it with `$CLAUDE_PROJECT_DIR/.claude/unishare/core/hooks/agent-brain` when wiring. |
| `log_hook.py` | pipeline_patterns event logger | Reference only: needs that project's `scripts/log.py`. |

To wire agent-brain's hooks into one project, copy the whole `hooks` object of `agent-brain/hooks.json` into
the project's `.claude/settings.json` and replace `${CLAUDE_PLUGIN_ROOT}/hooks/` with
`${CLAUDE_PROJECT_DIR}/.claude/unishare/core/hooks/agent-brain/`. The gate spans SubagentStart, SubagentStop and
Stop; wiring only one event gives it partial state.
