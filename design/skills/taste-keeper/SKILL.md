---
name: taste-keeper
description: "Keep the project's taste record so design follows the user's references, not defaults. Use before a design decision or when the user states a preference."
---

# Taste keeper

Taste record: the design file (DESIGN.md or taste notes), sections "Standing preferences" and "Decisions", plus
a sources list with "use when" and "used in" columns. If none exists, create them next to the design file before the
first decision.

## Before a design decision

1. Read "Standing preferences" and "Decisions".
2. Find this kind of decision's source in the sources list and open it; never rely on memory of it.
   For a UI kit, read the exact component's page.
3. Write: need, the agent default plus at least two other candidates with their sources, the pick and why.
   A decision with no source is an agent default: return to step 2 or ask the user.

## After

- Add to "Decisions" (newest first): date, decision, source used, file path where it shipped.
- First use of a source: set its "used in" cell in the sources list.
- The user stated or changed a preference: under "Standing preferences" record their words verbatim and dated,
  what it replaces, and any shipped page that now disagrees.
- Never delete history; strike it with "replaced by <date>".

## Precedence

The user's prototypes and references, then their words in the taste record, then inspiration sites, then installed
design skills. Limits from `unslop-design` apply at every level.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.