"""Global context guard (user rule 2026-11-29).
SessionStart (startup, resume, clear, compact): inject ledger/STATE.md or STATE.md, so no session re-reads handoffs.
PostToolUse: nudge once at 300K context and warn once at 360K; auto-compaction itself fires at 400K (autoCompactWindow).
A broken hook must never wedge a session: every failure exits 0 silently.
"""
import json, os, sys, tempfile

NUDGE, WARN = 300_000, 360_000
CAP = 9_000  # hook context is cut at 10,000 characters
TEMPLATE = """# STATE.md

Rewritten in place, never appended. 8 KB max. History goes to ledger/<date>/logs.md.

## Status
next:

## Tests

## Findings

## Waiting on the user

## U-turns

## Dead ends (do not retry)
"""


def state_path(cwd):
    folder = os.path.join(cwd, "ledger", "state")  # one file per session (<date>-lead<NN>.md); newest name wins
    if os.path.isdir(folder):
        names = sorted(n for n in os.listdir(folder) if n.endswith(".md"))
        if names:
            return f"ledger/state/{names[-1]}"
    for rel in ("ledger/STATE.md", "STATE.md"):
        if os.path.isfile(os.path.join(cwd, rel)):
            return rel
    if os.path.isdir(os.path.join(cwd, "ledger")):
        with open(os.path.join(cwd, "ledger", "STATE.md"), "w", encoding="utf-8") as f:
            f.write(TEMPLATE)
        return "ledger/STATE.md"
    return None


def context_tokens(transcript):
    with open(transcript, "rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 1_000_000))
        lines = f.read().decode("utf-8", "replace").lstrip("﻿").splitlines()
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            o = json.loads(line)
        except ValueError:
            continue
        u = (o.get("message") or {}).get("usage")
        if o.get("type") == "assistant" and u and not o.get("isSidechain"):
            return u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
    return 0


def say(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def main():
    inp = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))  # Windows stdin is not UTF-8 by default
    event, cwd = inp.get("hook_event_name"), inp.get("cwd") or os.getcwd()
    if event == "SessionStart":
        lanes = os.path.join(cwd, "ledger", "lanes.md")  # parallel sessions: each finds its own state file there
        rel = "ledger/lanes.md" if os.path.isfile(lanes) else state_path(cwd)
        if not rel:
            return
        text = open(os.path.join(cwd, rel), encoding="utf-8").read()
        if len(text) > CAP:
            text = text[:CAP] + "\n[STATE.md is over 8 KB and was cut here: shorten it now]"
        say(event, f"{rel} (injected by hook; do not Read it again). Continue from its next: line.\n\n{text}")
    elif event == "PostToolUse" and not inp.get("agent_id"):
        level = (lambda c: 2 if c >= WARN else 1 if c >= NUDGE else 0)(context_tokens(inp["transcript_path"]))
        marker = os.path.join(tempfile.gettempdir(), f"state-guard-{inp.get('session_id')}")
        last = int(open(marker).read() or 0) if os.path.exists(marker) else 0
        if level != last:
            open(marker, "w").write(str(level))  # lower after a compaction, so the nudge re-arms
        if level <= last:
            return
        rel = "ledger/STATE.md" if os.path.isdir(os.path.join(cwd, "ledger")) else "STATE.md"
        if level == 1:
            say(event, f"Context passed 300K. Keep {rel} current: rewrite it in place now (Status with next:, Tests, "
                       "Findings, Waiting on the user, U-turns, Dead ends; 8 KB max). At the next stage end, hand over to a "
                       f"fresh session (auto permissions, prompt \"Resume from {rel}\"; in T3 Code t3_thread_launch).")
        else:
            say(event, f"Context passed 360K; auto-compaction fires at 400K. Finish only the current step, rewrite {rel} "
                       "now, then hand over to a fresh session. Start nothing new in this one.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        main()
    except Exception as e:  # noqa: BLE001
        print(f"state_guard skipped: {e}", file=sys.stderr)
