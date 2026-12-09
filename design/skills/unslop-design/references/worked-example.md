# Worked example: review and fix a concept page hero

## Input situation

A builder hands over the first cut of a "Kafka partitions" concept page for review before the user sees it.
The project's design file sets one accent (`#2563eb`) and an 8 px radius. Built HTML, trimmed to the parts that
matter:

```html
<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Kafka partitions</title><style>
:root { --accent:#2563eb; }
.hero { padding: 18px 24px; background: radial-gradient(circle at 50% 0, #7c3aed55, transparent 60%); }
.btn-primary { background: var(--accent); color: #fff; border-radius: 8px; padding: 8px 16px; }
.card { border-radius: 12px; padding: 16px; margin: 10px; }
</style></head><body>
<section class="hero">
  <p class="eyebrow">THE GAP</p>
  <h1>Ship streams from the <em>shell.</em></h1>
  <p class="meta">Kafka &middot; Flink &middot; Iceberg</p>
  <p>Real throughput. Zero drama. 99.99% uptime.</p>
  <a class="btn-primary" href="/start">Start &rarr;</a>
  <a class="btn-primary" href="/docs">Docs &nearr;</a>
  <a class="btn-primary" href="/demo">Watch demo &rarr;</a>
</section>
<section class="cards">
  <div class="card"><h3>Fast</h3><p>&#x2728; Built for speed.</p></div>
  <div class="card"><h3>Durable</h3><p>Never lose a record.</p></div>
  <div class="card"><h3>Scalable</h3><p>Grows with you.</p></div>
</section>
</body></html>
```

## Machine pass

A scanner for the tells and bans that can be read from HTML and CSS. It does not replace the screenshot: tells 4,
6 (as an icon), 7, 9, 10, 12 to 15 and 18 to 20, and the main-visual check, need eyes on the render.

```python
"""Flag the machine-detectable slop tells and hard bans in one built HTML page.

Covers tells 1, 2, 3, 5, 8, 16, 17 and bans (radial glow, gradient text, emoji), plus spacing off the
4-point scale and primary CTA count. The rest (cream ground, Instrument Serif, three icon cards, two-word
sentences...) need the screenshot.
"""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

GRID = {0, 4, 8, 12, 16, 24, 32, 48, 64}
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27bf]")


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, str]] = []
        self.found: list[str] = []
        self.primary = 0

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        self.primary += "btn-primary" in cls.split()
        self.stack.append((tag, cls))

    def handle_endtag(self, tag):
        while self.stack and self.stack.pop()[0] != tag:
            pass

    def handle_data(self, text):
        text, tags = text.strip(), [t for t, _ in self.stack]
        if not text or {"style", "script"} & set(tags):
            return
        if "a" in tags and re.search(r"[\u2192\u2197]\s*$", text):
            self.found.append(f"tell 1 arrow on a button: {text!a}")
        if "\u00b7" in text:
            self.found.append(f"tell 2 interpuncts: {text!a}")
        if "p" in tags and text.isupper() and len(text.split()) <= 3:
            self.found.append(f"tell 3 eyebrow: {text!a}")
        if "em" in tags and "h1" in tags:
            self.found.append(f"tell 5 italic word in the headline: {text!a}")
        for word, n in (("quiet", 8), ("real", 16)):
            if re.search(rf"\b{word}\b", text, re.I):
                self.found.append(f"tell {n} the word {word!r}: {text!a}")
        if re.search(r"\d+(\.\d+)?\s*(%|[KMB]\+)", text):
            self.found.append(f"tell 17 statistic, needs a source: {text!a}")
        if EMOJI.search(text):
            self.found.append(f"BAN emoji: {text!a}")


html = Path(sys.argv[1]).read_text(encoding="utf-8")
page = Page()
page.feed(html)
css = " ".join(re.findall(r"<style>(.*?)</style>", html, re.S))
if "radial-gradient" in css:
    page.found.append("BAN radial glow")
if re.search(r"background-clip:\s*text", css):
    page.found.append("BAN gradient text")
for prop, values in re.findall(r"(padding|margin|gap):\s*([^;]+);", css):
    off = [v for v in re.findall(r"(\d+)px", values) if int(v) not in GRID]
    if off:
        page.found.append(f"spacing off the 4-point scale: {prop} {values.strip()}")
if page.primary > 2:
    page.found.append(f"{page.primary} primary CTAs in one view")
print("\n".join(page.found) or "no machine-detectable tells")
sys.exit(1 if any(f.startswith(("BAN", "spacing", "tell 17")) or "CTAs" in f for f in page.found) else 0)
```

```text
$ python3 scan_tells.py before.html        (exit 1)
tell 3 eyebrow: 'THE GAP'
tell 5 italic word in the headline: 'shell.'
tell 2 interpuncts: 'Kafka \xb7 Flink \xb7 Iceberg'
tell 16 the word 'real': 'Real throughput. Zero drama. 99.99% uptime.'
tell 17 statistic, needs a source: 'Real throughput. Zero drama. 99.99% uptime.'
tell 1 arrow on a button: 'Start \u2192'
tell 1 arrow on a button: 'Docs \u2197'
tell 1 arrow on a button: 'Watch demo \u2192'
BAN emoji: '\u2728 Built for speed.'
BAN radial glow
spacing off the 4-point scale: padding 18px 24px
spacing off the 4-point scale: margin 10px
3 primary CTAs in one view
```

## Verdict on the first cut

```text
VERDICT: FAIL
- [FAIL] Tell budget - 9 tells on one page (budget 2)
- [FAIL] Hard bans - radial glow behind the hero, sparkle emoji in a card, invented statistic "99.99% uptime"
- [FAIL] Reasons - no tell has a stated reason
- [FAIL] System - 3 primary CTAs (max 2); padding 18px and margin 10px off the 4-point scale; radius 8 and 12 (one scale: 8)
FIXES:
1. .hero: drop radial-gradient; padding 16px 24px
2. h1: one plain sentence, no <em>; drop the "THE GAP" eyebrow and the "Kafka / Flink / Iceberg" interpunct line
3. "Real throughput. Zero drama. 99.99% uptime.": cut; no measured source exists
4. CTAs: one primary, no arrows; it goes to the walkthrough, the next step
5. Three icon cards: replace with three comparable partitioner strategies, title + one fact each, no emoji
6. .card: margin 12px, radius 8px
```

Tell table (section 2 numbers; region is the screenshot area):

| Tell | Where | Stated reason | Keep or cut |
|---|---|---|---|
| 1 arrows on every button | hero CTAs | none | cut |
| 2 interpuncts | hero meta line | none | cut |
| 3 eyebrow | above h1 | none | cut |
| 5 one italic word | h1 "shell." | none | cut |
| 11 glow behind the hero | `.hero` background | none | cut (also a hard ban) |
| 14 three icon cards | cards row | none | cut |
| 16 the word "real" | hero copy | none | cut |
| 17 made-up stat | hero copy | none | cut (also a hard ban) |
| 18 two-word sentences | "Zero drama." | none | cut |

The scanner found 7 of these 9; tells 14 and 18 came from reading the screenshot.

## Second cut

```html
<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Kafka partitions</title><style>
:root { --accent:#2563eb; }
.hero { padding: 16px 24px; }
.btn-primary { background: var(--accent); color: #fff; border-radius: 8px; padding: 8px 16px; }
.card { border-radius: 8px; padding: 16px; margin: 12px; }
</style></head><body>
<section class="hero">
  <h1>How Kafka spreads a topic's records across partitions</h1>
  <p>A producer picks a partition by key hash, so every record for one key lands in order on one partition.</p>
  <img src="partition-figure.svg" alt="Three partitions of a topic with offsets">
  <a class="btn-primary" href="/kafka/partitions/walkthrough">Step through a produce call</a>
</section>
<ol class="steps"><li>Hash the key.</li><li>Take it modulo the partition count.</li><li>Append at the next offset.</li></ol>
<section class="cards">
  <div class="card"><h3>Key hash</h3><p>Order per key; hot keys skew one partition.</p></div>
  <div class="card"><h3>Round robin</h3><p>Even spread; no order across records.</p></div>
  <div class="card"><h3>Custom</h3><p>Your rule; you own the skew.</p></div>
</section>
</body></html>
```

```text
$ python3 scan_tells.py after.html         (exit 0)
no machine-detectable tells
```

Tell table: 7 (cards) for three comparable strategies, reason "repeated, comparable items"; 9 (numbered list)
for the three real steps of a produce call, reason "a real sequence". Two tells, both with reasons.

```text
VERDICT: PASS
- [PASS] Tell budget - 2 tells, both with a stated reason
- [PASS] Hard bans - none
- [PASS] System - one accent, one primary CTA, spacing on 4/8/12/16/24, one radius (8 px), one H1
```

Then the 10-item self-review from section 4 of the reference, each PASS or FAIL, on the screenshot at desk and
phone width.

Checked: ran `scan_tells.py` with Python 3.13 on both pages (exit 1, then exit 0). The screenshot items were not
run here.
