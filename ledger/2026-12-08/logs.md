# Logs 2026-12-08

## Scout
- Inventoried `.claude/` in every DE_LT and AI_projects repo plus `~/.claude`.
- 9 repos carry their own copies of skills; `stack-diagram`, `apiv-method`, `python-standards`,
  `verification-gate` are copied into 6+ repos each.
- `agent-brain` already splits skills into domain plugins, but plugins install into
  `~/.claude/plugins/cache/<sha>`: every edit needs commit + `marketplace update`. Rejected as the
  load path for a local layer.
- Probe (scratchpad/jt): a skill junctioned into `.claude/skills/<name>` and an agent folder
  junctioned into `.claude/agents/<pack>/` are both discovered by `claude -p`. Chosen load path:
  junctions, live, one copy.
- File reads on D: are ~80 ms each (antivirus); full hash scan takes minutes. Run scans in background.

## Build
- Harvest copied 205 sources into packs (2 runs; first crashed, see errors.md).
- Tests 20 GREEN after 4 RED rounds (attach, sync-all, preload deps, rules copies).
- End-to-end `claude -p` in a fresh project: first run showed rules not loaded and 22 design skills hidden;
  fixed (rules copies in .claude/rules, stack-diagram unhidden, preload deps); rerun: all 5 checks pass.
- Detach on the e2e project: 0 links, 0 rules left; layer canaries intact; folder deleted.
- Independent Sonnet review launched on tools + tests.
- Review fixes: 13 findings fixed, 9 tests added, 29 GREEN; smoke attach/detach on real layer OK.
