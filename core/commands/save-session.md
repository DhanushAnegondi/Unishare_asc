---
description: Save a summary of the current session to the Obsidian vault
argument-hint: "[optional short title for the session]"
allowed-tools: Write, Bash, Read
---

You are saving a durable note of the **current Claude Code session** into the user's
Obsidian vault. This is for the user's future self — write it so it is useful when
read cold, weeks later, with no memory of this conversation.

## Where to save

Write a single markdown file to:

`F:\AI_personal\AI_Second\claude-sessions\`

Filename format: `YYYY-MM-DD-<slug>.md`
- Use today's date.
- `<slug>` = a short kebab-case slug derived from `$ARGUMENTS` if provided,
  otherwise from the main topic of the session.
- If a file with that exact name already exists, append `-2`, `-3`, etc.

To get the date on Windows PowerShell, run: `Get-Date -Format "yyyy-MM-dd HH:mm"`

## What to write

Use this exact structure (Obsidian-friendly frontmatter + sections). Fill every
section from what actually happened this session — do not invent. Omit a section
only if it is genuinely empty.

```markdown
---
title: <human-readable title>
date: <YYYY-MM-DD HH:mm>
project: <the working directory / repo this session was about>
tags: [claude-session]
---

# <title>

## Summary
2–4 sentences: what this session was about and the outcome.

## What was done
- Bullet list of concrete changes, decisions, and findings.
- Reference files as paths so they're clickable later.

## Key decisions & why
- Decision → reasoning. Capture the *why*, not just the what.

## Open threads / next steps
- [ ] Anything left unfinished or worth doing next.

## Useful references
- Files touched, links, commands, or vault notes ([[wikilinks]] welcome).
```

## Steps

1. Determine the working directory / project this session concerned.
2. Compose the note from the real conversation history above.
3. Get the current date/time via PowerShell.
4. Build the filename and confirm it doesn't collide.
5. Write the file with the Write tool.
6. Report back the full path of the saved note in one line.

Session title hint from the user (may be empty): $ARGUMENTS
