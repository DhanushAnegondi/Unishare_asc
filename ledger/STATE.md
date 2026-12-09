# STATE

Rewrite in place at every stage end. 8 KB max. History: `ledger/2026-12-08/logs.md`.

## Status
- Layer built: core 25 skills/8 agents, de 16/12, ai 12/7, design 32/4, vendor pstack 59/2, ponytail 6, firecrawl 8.
- attach.py works end to end (verified with `claude -p` in a fresh project under D:\Projects, then detached and
  deleted): skills, agents, rules all load; detach leaves no links and the layer intact.
- No existing project was changed. Registry `attached.json` is empty.
- Independent review FAIL (13 findings) -> all fixed, 29 GREEN; results/s1/review.md.
- next: user decisions below; optional commit.

## Tests
- `python -m unittest discover tests`: 29 GREEN (results/s1/green.txt). RED files: red.txt, red-sync-all.txt,
  red-deps.txt, red-rules.txt, red-review.txt. Mutation: results/s1/mutation.txt (3 caught).

## Findings
- agent-brain-github (11-30) is the newest copy of every overlapping skill/agent; it is the base.
- Forks kept under own names: ml-python-standards, ml-verification-gate, ml-builder/reviewer/scribe.
- stack-diagram unhidden (agent-brain had disable-model-invocation).

## Waiting on the user
- Whether to migrate existing projects to attach (would replace their .claude/skills copies) - not done.
- Whether global ~/.claude hooks/commands should point at core/hooks and core/commands (copies today).
- git: initialised, nothing committed.

## U-turns
- Plugin marketplace rejected: installs copy to cache by commit; edits need commit + update.
- CLAUDE.md @imports replaced by .claude/rules copies (imports outside project need approval).

## Dead ends
- Junctioned folder inside .claude/rules: not loaded. Do not retry.
- Full content hash of skill folders on D:: minutes (antivirus per open). Use scandir stats.
