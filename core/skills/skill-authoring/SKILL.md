---
name: skill-authoring
description: "Format and quality rules for skill and agent files. Use when writing, reviewing or promoting a skill or agent."
---
# Skill and agent authoring standard

Skills follow the Agent Skills specification. Agents keep their native runtime format; the skills specification does not define agent configuration. Review structure and real behavior separately. The instructions carry the quality: a reader who follows the steps literally must get the same result.

## Rules

Skill file (`plugins/<domain>/skills/<name>/SKILL.md`)
1. Frontmatter has `name` (1-64 lowercase letters, digits, hyphens; equals the folder name; no leading, trailing or repeated hyphen) and `description` (1-1024 characters: capability, then when to use it). Quote YAML-sensitive punctuation. Optional: `license`, `compatibility` (up to 500 characters), string-valued `metadata`, experimental `allowed-tools`. Own skills keep the description under 300 bytes.
2. The body has, in this order: `## Rules` (or `## Steps`) as a numbered list, `## Defaults` when a decision recurs, an optional `## Patterns` table, and `## Checklist`. Number lines `1. `, `2. `; one concrete action each: a command to run, a file to write, a value to set.
3. Each rule is checkable: a reviewer can point at output and say pass or fail. If a rule depends on a known practice, write the practice inline (the flag, the value, the file). Hedges such as `consider using`, `where appropriate`, `as needed` and the phrase `best practice` are banned in prose; `tests/discipline.test.js` enforces it.
4. `## Checklist` is `- [ ]` items, each a yes/no criterion verified by looking at the output, not at the effort spent.
5. For a rule that is easy to misread, add one `Good:` and `Bad:` pair of two lines. At most two pairs per skill.
6. Keep `SKILL.md` under 500 lines and short; put conditional guidance in `references/`, repeatable work in `scripts/`, output templates in `assets/templates/`. Link resources from the entry with relative paths, one level deep. Skip empty directories.
7. Write for an agent that already programs: no definitions of common terms, motivation, history or encouragement. No emojis, no marketing words ("robust", "seamless", "leverage"), no hedging filler.
8. No duplication across skills: name the sibling skill and read its instructions when needed. Do not preload the catalog.
9. Current practice only. Name the version where behavior changed (Python 3.12+, Pydantic v2, SQLAlchemy 2.0, Airflow 3 TaskFlow, dbt 1.8+ unit tests, GX Core 1.x, Iceberg v2/v3). No deprecated tools, no `typing.List`, no `setup.py`, no Lambda architecture as a default. Skills hold their rules inline: no URLs and no step that sends the agent to browse docs.

Agent file (`plugins/<domain>/agents/<name>.md`)
10. Native Claude agents require `name` and `description`; declare `tools` and `skills` (a YAML list of existing skill names) explicitly. Set `memory` only when durable memory serves the role; omit it for the report-only reviewer, because enabling memory adds Read, Write and Edit. Never set `model`; the installer's session decides. Do not claim native tool restriction for Codex without evidence.
11. The body covers selection, minimum inputs, role-specific decisions, concrete outputs and authority boundaries, under 60 lines. Preload `agent-contract` instead of repeating workflow stages, plugin names, council scripts or retry counts.
12. The description separates the role from its neighbours. The output names evidence and the next owner, not a bare DONE. Read-only reviewers return findings for the orchestrator to persist, and their tools list must not contradict that.

Workflow and validation
13. Take tier selection and process precedence from `delivery-loop` (tiers reference). Do not add blanket file-count sprints, compulsory delegation, full-suite reruns per turn or documentation-only image capture. Named sprint exits and explicit project safety rules stay required. BMAD is background only.
14. Run `claude plugin validate` on each changed plugin, and `skills-ref validate <skill-directory>` when installed; report which validator ran.
15. Test one realistic new-project intake, one unsupported-command fallback and one task handoff on raw task artifacts, without giving the evaluator the intended findings. Record what the role produced and its limits. A passing structure check is not evidence of better decisions.

Good: 3. Run `uv run pytest -q` and save the output to `results/<sprint>/run/green.out`.
Bad: 3. Make sure tests are run when useful.

## Checklist

- [ ] Frontmatter name equals the folder name; description is under 300 bytes and unchanged unless intended
- [ ] Body has a numbered list of concrete steps, a `## Checklist`, and at most two Good/Bad pairs
- [ ] No banned vague phrase, no URL, no instruction to browse docs, no model name or version
- [ ] Every rule names a command, file or value; every checklist item is yes/no
- [ ] The validator that ran is named; the behavioral test results are recorded
- [ ] An agent file under 60 lines preloads `agent-contract` and omits `memory` if report-only

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
