# Worked example: audit of a teaching site's first five minutes

Follows the method in [the audit reference](FIRST_FIVE_MINUTES_CLARITY_AUDIT.md). The step times below are an
example walk, given to show the arithmetic; a real audit records its own.

## Settings fixed before the walk

- Aha moment: a newcomer steps through the Kafka partitions walkthrough and can say which partition a keyed
  record lands on (one sentence, restated for the inner page as "can say which partition record key 42 lands on").
- Entry points: `/`, then `/kafka/partitions` opened cold from a pasted link.
- Fresh profile: Playwright MCP keeps a persistent profile unless started with `--isolated`, so the walk uses
  `npx @playwright/mcp@latest --isolated`. First check on the page: `localStorage.length === 0`.
- Widths: 1440 x 900 and 390 x 844, each walked and timed. The log below is the 390 walk, which had two extra steps.

## Report (as written to the review folder)

```markdown
## First Five Minutes Audit: data-engineering teaching site
Aha moment: a newcomer steps through the Kafka partitions walkthrough and can say which partition a keyed record lands on.
Current: 8 steps, 1.6 min, score 14/20
Target:  4 steps, 0.6 min, score 18/20

### Step log
| # | Step | Type | Time (s) | Required? | Drop-off risk | Why it exists |
|---|---|---|---|---|---|---|
| 1 | Read the home title and sentence | read | 6 | yes | L | Entry point |
| 2 | Open the menu (390 only) | click | 2 | yes | M | Menu collapses on phone |
| 3 | Find "Kafka partitions" in the branched menu | decide | 9 | yes | M | No start action on the home page |
| 4 | Read the page intro | read | 12 | yes | L | Context for the figure |
| 5 | Scroll to the figure | read | 8 | yes | M | Figure sits below two sections at 390 |
| 6 | Switch complexity from production to basic | decide | 10 | no | H | Toggle defaults to the busiest level |
| 7 | Press Next four times | click | 20 | yes | L | The walkthrough itself |
| 8 | Open a "deep dive" link to a planned page, get 404 | wait | 30 | no | H | Planned page rendered as a link |

### Scorecard
| Check | Score |
|---|---|
| Clear in 5 seconds | 1 |
| Steps to aha | 1 |
| Time to aha | 2 |
| Try before sign-up | 2 |
| Install or infra needed | 2 |
| Config before use | 1 |
| First screen | 2 |
| Single primary CTA | 2 |
| First-run errors | 1 |
| Onboarding measured | 0 |

### Top friction (ranked by drop-off risk x time)
1. Step 8, 404 from a deep-dive link: a dead end costs the visit -> delete -> planned pages render as quiet text, not links.
2. Step 6, complexity toggle on production: the first figure is the busiest one -> default -> open on basic.
3. Step 3, find the topic in the menu: no start action on the home page -> automate -> one primary action on the home page that opens the walkthrough.
4. Step 5, figure below two sections at 390 -> default -> the figure first, prose after, at phone width.
5. Step 2, menu toggle at 390 -> delete -> removed from the default path by fix 3.

### New default path
1. Read the home title and sentence (6 s).
2. Press the one primary action, "Step through a Kafka partition" (2 s).
3. Read the figure's one-line intro (8 s).
4. Press Next four times (20 s).

### Rewritten entry point
Title, one plain sentence of purpose, the partition figure at rest, one primary action: "Step through a Kafka partition".

### Metrics to add
- TTV, step completion funnel, first-run error rate. The site has no analytics, so "Onboarding measured" stays 0
  until the user decides on one; the target reaches 18 without it.
```

Target arithmetic: four rows move from 1 to 2 (clear in 5 seconds, steps to aha 4 < 5, config before use, first-run
errors), so 14 + 4 = 18, at 36 s (0.6 min).

## Checking the report before linking it

```python
"""Check a first-five-minutes report: 10 scorecard rows scored 0-2, totals and step counts match the header."""
import re
import sys
from pathlib import Path

CHECKS = ["Clear in 5 seconds", "Steps to aha", "Time to aha", "Try before sign-up", "Install or infra needed",
          "Config before use", "First screen", "Single primary CTA", "First-run errors", "Onboarding measured"]
text = Path(sys.argv[1]).read_text(encoding="utf-8")
errors = []
scores = dict(re.findall(r"^\| ([A-Z][^|]+?) \| ([0-9]) \|$", text, re.M))
if list(scores) != CHECKS:
    errors.append(f"scorecard rows differ from the method's ten: {list(scores)}")
if any(int(v) > 2 for v in scores.values()):
    errors.append("a check scored above 2")
steps, minutes, stated = re.search(r"^Current: (\d+) steps, ([\d.]+) min, score (\d+)/20", text, re.M).groups()
log = re.findall(r"^\| (\d+) \| .+? \| (\w[\w-]*) \| (\d+) \| (yes|no) \| ([HML]) \|", text, re.M)
total = sum(int(v) for v in scores.values())
if total != int(stated):
    errors.append(f"score {stated} stated, rows sum to {total}")
if len(log) != int(steps):
    errors.append(f"{steps} steps stated, {len(log)} logged")
if abs(sum(int(r[2]) for r in log) / 60 - float(minutes)) > 0.05:
    errors.append(f"{minutes} min stated, log sums to {sum(int(r[2]) for r in log) / 60:.2f}")
print("\n".join(errors) or f"ok: {total}/20, {'pass' if total >= 16 else 'fix before any new page'}")
sys.exit(1 if errors else 0)
```

```text
$ python3 check_report.py report.md                 -> ok: 14/20, fix before any new page (exit 0)
  header says 15/20                                 -> score 15 stated, rows sum to 14 (exit 1)
  step 6 removed from the log                       -> 8 steps stated, 7 logged; 1.6 min stated, log sums to 1.45 (exit 1)
  "Onboarding measured" row dropped                 -> scorecard rows differ from the method's ten (exit 1)
```

14 is under the pass bar of 16, so the five fixes come before any new page. The re-walk after the fixes is a new
report, not an edit of this one.

Checked: ran `check_report.py` with Python 3.13 on the report above and on the three mutations. The browser walk
itself was not run.
