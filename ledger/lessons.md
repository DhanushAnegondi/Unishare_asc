# Lessons

Newest on top. Each: pattern, why, the check that now catches it.

## 2026-12-08 A linked file is not a loaded file
- Pattern: skills and agents load through junctions, but `.claude/rules/` through a junction does not, and
  `@imports` that resolve outside the project wait for an approval prompt (silently skipped under `claude -p`).
- Check: end-to-end `claude -p` in a fresh project asking for each pack's rules heading. Unit tests alone passed
  while the rules never loaded.

## 2026-12-08 Curated skills may be hidden on purpose
- Pattern: agent-brain sets `disable-model-invocation: true` on leaf skills (reached via a hub skill or agent
  preload). Lifted as-is, `stack-diagram` became invisible to the model.
- Check: grep `disable-model-invocation` after any harvest; harvest.py UNHIDE keeps stack-diagram visible.

## 2026-12-08 Agents preload skills from other packs
- Pattern: code-reviewer preloads ponytail-review (vendor), docs-researcher preloads firecrawl. Attaching core
  alone left them without those skills.
- Check: attach.py resolves preload dependencies; test_pulls_in_pack_an_agent_preloads_from.

## 2026-12-08 Temp dir is not a project
- Pattern: Claude Code loaded no project CLAUDE.md under `D:\ClaudeTemp` (CLAUDE_CODE_TMPDIR).
- Check: run end-to-end probes in a folder under D:\Projects, then delete it.

## 2026-12-08 A guard on the last path part is not a guard
- Pattern: is_link() checked only the final component; a linked parent (.claude/skills -> layer) let writes land
  in the layer. Reviewer also found user junctions replaced because "is a link" was read as "is ours".
- Check: refuse linked .claude folders and the layer itself; replace only links recorded in the manifest.
