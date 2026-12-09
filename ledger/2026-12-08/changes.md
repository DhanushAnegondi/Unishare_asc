# Changes 2026-12-08

## Plan
1. Scan: hash every skill/agent across repos, find identical vs drifted copies. (lead)
2. Pick one canonical copy per skill: newest unless a diff shows project-specific edits. (lead)
3. Copy canonical skills/agents into `core|de|ai|design`, vendor pstack 0.15.51 + ponytail 5.3.3.
4. `tools/attach.py`: link packs into a project via junctions, write CLAUDE.md @imports, seed ledger.
5. `tools/catalog.py`: generate CATALOG.md, fail on missing SKILL.md frontmatter or name clashes.
6. Tests for attach/catalog (RED then GREEN), probe attach on a scratch project with `claude -p`.
7. README, STATE.md.

## Done (newest last)
- tools/harvest.py: explicit source map (SOURCES) per pack; copies missing items, --force to overwrite;
  strips agent-brain `plugin:` prefixes; renames forks (ml-python-standards, ml-verification-gate, ml-builder,
  ml-reviewer, ml-scribe). Why: one recorded, re-runnable provenance instead of hand copies.
- Canonical choice: agent-brain-github (11-30) for every overlap (newer than every project copy; project copies
  dated 12-07 share the 11-16 fingerprint). apiv-method from tinyGPT (agent-brain-github dropped it).
  pstack 0.15.51 and ponytail 5.3.3 vendored from the plugin cache; pstack blast-radius skipped (core keeps
  agent-brain's adapted copy).
- tools/attach.py: junction per skill, junction per pack agents/commands folder, CLAUDE.md @import block,
  .gitignore block, manifest, ledger seed, registry attached.json + --sync-all, --detach.
- tools/catalog.py: CATALOG.md + checks (dup names per kind, missing description, name != folder).
- tests/: 18 tests; RED results/s1/red.txt, red-sync-all.txt; GREEN results/s1/green.txt;
  mutation results/s1/mutation.txt (3 caught). Duplicate-agent test tightened after mutation showed it passed
  through a different error.
- core/hooks: agent-brain hooks require paths fixed to ../../skills (node load verified); README: none wired.
- RULES.md x4 drafted by Sonnet worker, reviewed by lead; added diagram-design references.
- core/templates: CLAUDE.md, ledger STATE/reviewer-brief/lessons.
