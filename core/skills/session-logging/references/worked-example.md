# Worked example: one High ticket across two compactions

Ticket s3-01 (composite watermark, High) of the orders pipeline runs in one long session. The project has `scripts/log.py`; its field names below (`ts`, `type`, `agent`, `task`, `message`, and `stage`/`verdict` on `gate`) are this project's schema. Read `python3 scripts/log.py --help` for yours before the first event.

## What gets recorded where

| Moment | Record | Location | Why there |
|---|---|---|---|
| Plan approved | `plan` event with tier and reason | `logs/events.jsonl` via `log.py` | High keeps tracked decisions |
| Migration fails in CI | `failure` event before any retry | `logs/events.jsonl` | Failures before retries |
| Fix chosen | `decision` event; ADR not needed (reversible pin) | `logs/events.jsonl` | ADR only for consequential decisions |
| Reviewer passes 01 | `gate` event written by the orchestrator from the reviewer's report | `logs/events.jsonl` and ticket `## Comments` | Read-only reviewer does not write |
| Every unit end and before compaction | Current state | `STATE.md` | A new session resumes from it |
| Lesson that changes later work | One line | `logs/LEARNINGS.md` via the logger | Durable lesson |

## Commands

```bash
python3 scripts/log.py plan "Tier: High - pipeline_state format change; spec scratch/s3-late-data/spec.md" \
  --agent orchestrator --task orders-pipeline/s3-01
python3 scripts/log.py failure "check_migration.py: DROP COLUMN failed on SQLite 3.31 in CI image; see results/s3/run/migrate-ci.out" \
  --agent db-developer --task orders-pipeline/s3-01
python3 scripts/log.py decision "CI image pinned to python:3.13-slim (SQLite 3.46); down-migration needs 3.35+" \
  --agent orchestrator --task orders-pipeline/s3-01
```

The `gate` event's `stage` and `verdict` go through whatever structured options `log.py --help` lists; do not pack them into the message. The failure message names the evidence file instead of pasting the traceback, which held the CI runner's environment.

Without `scripts/log.py` the same facts go by hand into `logs/PROGRESS.md`:

```markdown
- 2026-11-28T14:10Z failure s3-01 db-developer: DROP COLUMN failed on SQLite 3.31 (CI). results/s3/run/migrate-ci.out
- 2026-11-28T14:42Z decision s3-01 orchestrator: CI image pinned to python:3.13-slim (SQLite 3.46).
```

and into `logs/LEARNINGS.md`: `SQLite DROP COLUMN needs 3.35+; check sqlite3.sqlite_version in every runtime that runs migrations.`

## Compaction and resume, as the hooks do it

`plugins/core/hooks/session.js` handles four events. Its output, run on this session's state:

- PreCompact prints: "Keep in the summary: the user goal, decisions and corrections the user made, files changed, the path of STATE.md, open blocking findings and the exact next step with file:line. Drop tool output and file contents that can be read again."
- SessionStart (every source) adds `rules.md` and the text of `ledger/STATE.md` or `STATE.md` (cut at 9,000 characters), so the agent does not Read it again. With `source: compact` it also adds: "Context was just compacted. Continue from the next: line of the STATE.md below; it is current, the summary may not be."
- PostToolUse reads the end of the transcript and, once each, says "Context passed 300K. Rewrite STATE.md in place now..." and at 360K "Finish only the current step, rewrite STATE.md, then hand off to a fresh session." The levels re-arm after a compaction lowers the context.
- Stop, after the second `compact_boundary` (or when `~/.claude/agent-brain-usage.json` shows the 5-hour window at 85% or more before its reset time), blocks once per session with "This session has compacted 2 times. Hand off to a fresh session now:" and the steps to update `STATE.md` and resume with `claude --permission-mode auto "Resume from <status file path>"`.

None of these write a log entry. The resume is only as good as `STATE.md` at the moment of compaction, so it is written at every unit end, not at session end:

```markdown
# STATUS - orders-pipeline
Updated: 2026-11-28T15:25Z
Goal: s3 - late rows up to 48 h loaded exactly once; stg_customers on the same contract.
Done: 01 composite watermark merged; data-reviewer pass (logs/events.jsonl, ticket 01 Comments).
In progress: 03 lookback - tests/test_lookback.py:41 boundary case red as expected, implementation not started.
Next: implement window select in src/orders_pipeline/lookback.py:18; then make check.
Open blocking: none. Open gate: make test-integration (Docker not available on this host).
Decisions this session: CI image python:3.13-slim (SQLite 3.46). User correction: lookback 48 h, configurable.
```

## Session journal at the hand-off

The second compaction triggered the handoff, so `logs/sessions/2026-11-28-s3.md` is written from the [session journal template](../assets/templates/session-journal.md):

```markdown
# Session: 2026-11-28 s3 late data
Project / active scope: orders-pipeline / tickets 01 (closed), 03 (in progress)
Spec and loop: scratch/s3-late-data/spec.md; delivery-loop
Actual agents: orchestrator (plan only); db-developer on 01;
  data-reviewer on 01; etl-developer on 03
## Outcomes and evidence
01 merged; check_migration.py forward+back, make check exit 0 (results/s3/run/01-*.out)
## Decisions and failures
CI SQLite 3.31 broke DROP COLUMN -> image pinned (decision 14:42Z). No unresolved failures.
## Lessons
Migrations state their minimum SQLite version and the rehearsal prints the runtime's.
## Resume here
03, etl-developer: src/orders_pipeline/lookback.py:18; prerequisite none; command make check; open gate make test-integration.
Automation gaps: no hook writes events; all events above were logged by hand through log.py.
```

## Checking the stream before handing off

A short check, run in the fast check, catches broken lines, local times, a `gate` without its fields and credentials pasted into messages. Adjust `REQUIRED` to the project logger's schema.

```python
import json
import re
from datetime import datetime, timedelta

SECRET = re.compile(
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:password|token|secret)\s*[=:]\s*\S+"
    r"|[a-z]+://[^\s:/@]+:[^\s@/]+@"
)
REQUIRED = {"ts", "type", "agent", "task", "message"}


def check(path: str) -> list[str]:
    problems, last = [], None
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, start=1):
            try:
                event = json.loads(line)
            except json.JSONDecodeError as err:
                problems.append(f"{n}: not JSON ({err.msg})")
                continue
            if not isinstance(event, dict):
                problems.append(f"{n}: not a JSON object")
                continue
            if missing := REQUIRED - event.keys():
                problems.append(f"{n}: missing {sorted(missing)}")
                continue
            try:
                ts = datetime.fromisoformat(event["ts"])
            except (TypeError, ValueError):
                problems.append(f"{n}: ts is not ISO-8601")
                continue
            if ts.utcoffset() != timedelta(0):
                problems.append(f"{n}: ts is not UTC")
            elif last and ts < last:
                problems.append(f"{n}: ts earlier than an earlier line")
            else:
                last = ts
            if event["type"] == "gate" and not {"stage", "verdict"} <= event.keys():
                problems.append(f"{n}: gate without stage/verdict")
            if SECRET.search(line):
                problems.append(f"{n}: looks like a secret")
    return problems
```

The entry point prints `ok` or the problems and exits 1 when there are any.

`datetime.fromisoformat` accepts the trailing `Z` from Python 3.11. On the four events above it prints `ok`. With three bad lines appended (a `+02:00` time with a `postgres://loader:...@` URL, a `gate` missing `stage`, a hand-typed note):

```text
5: ts is not UTC
5: looks like a secret
6: gate without stage/verdict
7: not JSON (Expecting value)
```

Checked: ran `session.js` `respond()`/`heavy()` for the PreCompact, SessionStart, Stop and usage outputs quoted above; ran `check_journal.py` on the clean and broken streams, plus a non-object line and a bad timestamp, with Python 3.13.18; `ruff check`, `ruff format --check` and `pyright` on it. The `log.py` commands are not run (no project logger here).
