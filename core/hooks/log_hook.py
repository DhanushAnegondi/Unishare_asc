"""Claude Code hook handler: turns hook events into logkit events. Never blocks."""
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parent.parent.parent)
sys.path.insert(0, str(ROOT / "scripts"))

CLOSED = {"done", "resolved", "wontfix"}
MAX_TICKETS = 15
MAX_LOOPS = 10
SKIP_DIRS = {".venv", ".git", "node_modules", "results", "logs"}
REMINDER = "Log with scripts/log.py; break big tasks down per sprint-flow and run them through delivery-loop gates."
_STAGE = re.compile(r"^Stage:\s*(.+?)\s*$", re.MULTILINE)
_ITERATION = re.compile(r"^Iteration:\s*(.+?)\s*$", re.MULTILINE)
_STATUS = re.compile(r"^\W*Status\W*:\s*(\S+)", re.IGNORECASE | re.MULTILINE)


def _tail(path: Path, n: int) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()[-n:]
    except OSError:
        return []


def _tracker_files(tail: str) -> list[Path]:
    """Root tracker files first, then one level of sub-projects; skips tooling dirs."""
    root_hits = sorted(ROOT.glob(f".scratch/{tail}"))
    sub_hits = sorted(p for p in ROOT.glob(f"*/.scratch/{tail}")
                      if p.relative_to(ROOT).parts[0] not in SKIP_DIRS)
    return [*root_hits, *sub_hits]


def _open_tickets() -> list[str]:
    found: list[str] = []
    for path in _tracker_files("*/issues/*.md"):
        try:
            match = _STATUS.search(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        if match and match.group(1).lower().strip(".,;") not in CLOSED:
            found.append(f"- {path.relative_to(ROOT).as_posix()} ({match.group(1)})")
    return found[:MAX_TICKETS]


def _delivery_loops() -> list[str]:
    found: list[str] = []
    for path in _tracker_files("*/loop.md"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        stage = _STAGE.search(text)
        if not stage:
            continue
        iteration = _ITERATION.search(text)
        rel = path.relative_to(ROOT).parts
        label = path.parent.name if rel[0] == ".scratch" else f"{rel[0]}/{path.parent.name}"
        found.append(f"- {label}: stage {stage.group(1)}, "
                     f"iteration {iteration.group(1) if iteration else '?'}")
    return found[:MAX_LOOPS]


def _session_context() -> str:
    logs = ROOT / "logs"
    sections = [
        ("Recent progress", _tail(logs / "PROGRESS.md", 10)),
        ("Recent learnings", _tail(logs / "LEARNINGS.md", 5)),
        ("Open tickets", _open_tickets()),
        ("Delivery loops", _delivery_loops()),
    ]
    blocks = [f"{title}:\n" + "\n".join(lines) for title, lines in sections if lines]
    return "\n\n".join([*blocks, REMINDER])


def _on_session_start(logkit, p: dict) -> None:
    session = p.get("session_id") or "unknown"
    (ROOT / "logs").mkdir(parents=True, exist_ok=True)
    (ROOT / "logs" / ".current_session").write_text(session, encoding="utf-8")
    logkit.append_event(ROOT, "session", f"start ({p.get('source')})", session=session)
    out = {"hookSpecificOutput": {"hookEventName": "SessionStart",
                                  "additionalContext": _session_context()}}
    sys.stdout.write(json.dumps(out))


def _on_subagent_start(logkit, p: dict) -> None:
    agent = p.get("agent_type") or "unknown"
    logkit.append_event(ROOT, "agent", f"start {p.get('agent_id')}", agent=agent,
                        session=p.get("session_id"))


def _on_subagent_stop(logkit, p: dict) -> None:
    agent = p.get("agent_type") or "unknown"
    last = p.get("last_assistant_message")
    msg = f"stop {str(last)[:1500]}" if last else "stop"
    logkit.append_event(ROOT, "agent", msg, agent=agent, session=p.get("session_id"))


def _on_post_tool_use(logkit, p: dict) -> None:
    if p.get("tool_name") not in ("Agent", "Task"):
        return
    ti = p.get("tool_input") or {}
    logkit.append_event(
        ROOT, "handoff", "delegated: " + str(ti.get("prompt") or "")[:500],
        agent=ti.get("subagent_type") or "general-purpose",
        model=ti.get("model"), task=ti.get("description"),
        data={"response": logkit.redact(str(p.get("tool_response")))[:1500]},
        session=p.get("session_id"),
    )


def _on_failure(logkit, p: dict) -> None:
    err = p.get("error") or p.get("tool_response")
    logkit.append_event(ROOT, "error", f"{p.get('tool_name')} failed: {str(err or '')[:1000]}",
                        session=p.get("session_id"))


def _on_session_end(logkit, p: dict) -> None:
    logkit.append_event(ROOT, "session", f"end ({p.get('reason')})", session=p.get("session_id"))


HANDLERS = {
    "SessionStart": _on_session_start,
    "SubagentStart": _on_subagent_start,
    "SubagentStop": _on_subagent_stop,
    "PostToolUse": _on_post_tool_use,
    "PostToolUseFailure": _on_failure,
    "SessionEnd": _on_session_end,
}


def run() -> None:
    # Bytes, not text: Windows decodes piped stdin as cp1252, the payload is UTF-8.
    payload = json.load(sys.stdin.buffer)
    if not isinstance(payload, dict):
        raise ValueError("hook payload must be a JSON object")
    handler = HANDLERS.get(payload.get("hook_event_name"))
    if handler:
        import logkit
        handler(logkit, payload)


def _record_error() -> None:
    try:
        logs = ROOT / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat()
        with (logs / "hook-errors.log").open("a", encoding="utf-8", newline="\n") as f:
            f.write(f"--- {stamp}\n{traceback.format_exc()}\n")
    except Exception:
        pass


def main() -> int:
    try:
        run()
    except BaseException:
        _record_error()
    return 0


if __name__ == "__main__":
    sys.exit(main())
