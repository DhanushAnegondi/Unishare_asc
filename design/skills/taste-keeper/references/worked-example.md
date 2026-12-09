# Worked example: a rejected card style, recorded and replaced

Replays a real correction from [requests](../../engineering-components/references/requests.md) (Components and
layout, 2026-11-25) in a project that already has `DESIGN.md` and `docs/sources.md`.

## Input situation

The listing page shipped a boxed scenario card on 2026-11-24, taken from the UI kit's Card page as the agent's
first pick. The user looks at it and writes: "i don't my box style". They link https://astapable.com as the look
they want.

## Before the decision (steps 1 to 3)

1. Read "Standing preferences" and "Decisions": the 2026-11-24 row is the boxed card; no preference covers cards.
2. Sources list: astapable is new, so add it. Open the page itself and record what the card is made of, as numbers
   and parts, not adjectives: one large media tile, caption row with small grey tags left, title and one sentence
   right, no border, near-white page (251,251,251), ink (28,28,28).
3. Decision with the agent default and two other candidates:

```markdown
Need: listing card for topics.
A (agent default): keep the kit Card, remove its border.   Source: ui.shadcn.com card page.
B: borderless media tile plus caption row.                 Source: astapable.com home page (user's link).
C: plain topic list with a preview beside it.             Source: requests.md, topic list with preview.
Pick: B. The user's words reject the box; their link outranks a kit (precedence: references, words, sites, skills).
A keeps the kit's padding and shadow tokens, so it still reads as a box; C drops the media the topic pages need.
```

## After (the four bullets)

`DESIGN.md`, as left:

```markdown
## Standing preferences

- 2026-11-25 "i don't my box style" (listing cards). Replaces: decision of 2026-11-24 (boxed scenario card). Disagrees now: `src/pages/index.tsx` scenario grid.
- 2026-11-26 "consistent across every screen , intentional type scale , spacing rules applied everywhere". Replaces: nothing.

## Decisions

| Date | Decision | Source used | Shipped in |
|---|---|---|---|
| 2026-11-25 | Listing card: borderless media tile, caption row with tags left, title and one sentence right | https://astapable.com (card on home page, opened 2026-11-25) | `src/components/ListingCard.tsx` |
| 2026-11-24 | ~~Boxed scenario card~~ replaced by 2026-11-25 | https://ui.shadcn.com/docs/components/card (agent default) | `src/components/ScenarioCard.tsx` |
```

`docs/sources.md`, new row:

```markdown
| Source | Link | Use when | Used in |
|---|---|---|---|
| astapable | https://astapable.com | Listing and media cards | `src/components/ListingCard.tsx` (2026-11-25) |
```

Points that make it pass review: the user's words are copied with their typo, not tidied; the old decision is
struck and kept; the page that still shows the old style is named so the next task fixes it; the slop budget from
`unslop-design` still applies to the new card even though the user's reference chose it.

## A checker for the record

```python
"""Check a taste record: dated, quoted preferences; Decisions newest first, each with a source."""
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
prefs = re.search(r"^## Standing preferences\n(.*?)(?=^## )", text, re.S | re.M).group(1)
rows = re.findall(r"^\| (\d{4}-\d{2}-\d{2}) \| (.+?) \| (.+?) \| (.+?) \|$", text, re.M)
errors = []
for line in (l for l in prefs.splitlines() if l.startswith("- ")):
    if not re.match(r'- \d{4}-\d{2}-\d{2} "[^"]+"', line):
        errors.append(f"preference without a date and the user's quoted words: {line[:60]}")
dates = [r[0] for r in rows]
if dates != sorted(dates, reverse=True):
    errors.append(f"Decisions not newest first: {dates}")
for date, decision, source, shipped in rows:
    if not re.search(r"https?://|`?[\w./-]+\.\w+`?", source):
        errors.append(f"{date} {decision[:40]}: source is not a link or a file")
print("\n".join(errors) or f"ok: {len(rows)} decisions")
sys.exit(1 if errors else 0)
```

Results: the record above prints `ok: 2 decisions`, exit 0. Three broken copies each exit 1: the quote replaced by
a paraphrase ("wants consistency"), the two Decisions rows swapped, and the astapable source replaced by
"remembered from astapable".

Checked: ran `check_taste.py` with Python 3.13 on the record above and on the three mutations.
