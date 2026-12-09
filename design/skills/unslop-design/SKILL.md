---
name: unslop-design
description: "Check or build UI against the anti-slop rules (20 tells, hard bans). Use when building or reviewing a page, and before a screenshot reaches the user."
---

# Unslop design

Rules: `references/AVOID_AI_SLOP_DESIGN.md` (budget; 20 tells, section 2; 18 hard fixes, section 3; self-review,
section 4). Read sections 2 and 3 before a session's first UI edit.

## Building

- State a reason for each tell before use: no reason, no pattern.
- Budget: 2 tells per page. Hard bans: purple gradients, radial glows, gradient text, emoji or sparkle
  icons, stacked badges, invented statistics, the words seamless, elevate, unleash.
- System: one accent, spacing on 4/8/12/16/24/32/48/64, one radius scale, at most 2 primary actions per
  view, one H1, the main visual gets most room, cards carry title + one fact + one action.
- Motion only for state or interaction; honour `prefers-reduced-motion`.
- Numbers on screen are measured, sourced or computed in the open.
- This skill sets limits, the design file (DESIGN.md) sets direction, other design skills supply
  technique. On conflict: the user's references, the design file, this skill, then the others.

## Reviewing

Return a verdict:
```
VERDICT: PASS | FAIL
- [PASS/FAIL] <check> - note
FIXES (if FAIL): <specific list, file:line or screenshot region>
```
with:
1. A table of every tell per page: number, where (file:line or screenshot region), stated reason, keep or cut.
2. The section 4 self-review, each of its 10 items PASS or FAIL.
3. FAIL if any page has more than 2 tells, any hard ban, or a tell with no reason.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.