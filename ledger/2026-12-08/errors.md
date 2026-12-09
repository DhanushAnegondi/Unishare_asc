# Errors 2026-12-08

## Scan hung for minutes on design-taste-frontend
- Symptom: hash scan produced no output after 5+ min.
- Root cause: on Windows `os.path.getsize/getmtime` open each file; antivirus scans every open (~80 ms).
  1631-file skills took minutes.
- Fix: `os.scandir` entry stats (no open); content-hash only small text files near the top.

## scan.json written to D:\Projects
- Root cause: scan.py `os.chdir('D:/Projects')` before writing a relative output path.
- Fix: moved to scratchpad. Use absolute output paths in scripts that chdir.

## harvest.py crashed on core/hooks/agent-brain
- Symptom: FileNotFoundError core/hooks/agent-brain/SKILL.md.
- Root cause: rename step ran for every dest name that differs from its source, including a hooks dir.
- Fix: rename only for kind skills/agents (tools/harvest.py).

## Rules never loaded in an attached project
- Symptom: claude -p reported no pack rules; /context listed only user CLAUDE.md.
- Root cause 1: probe ran under D:\ClaudeTemp (no project memory there). Root cause 2: @imports through the
  junction resolve outside the project and wait for approval; .claude/rules through a junction is not read.
- Fix: attach copies RULES.md to .claude/rules/uni-<pack>.md with a marker; sync refreshes; tests added.

## 22 design skills invisible to the model
- Root cause: agent-brain marks leaf skills disable-model-invocation: true (by design, hub skill routes).
- Fix: unhide stack-diagram (user standard needs it per sprint); others stay reachable via engineering-components,
  agent preloads and /name. harvest.py UNHIDE keeps the fix on re-harvest.
