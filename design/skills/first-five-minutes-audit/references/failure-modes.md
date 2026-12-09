# Failure modes: first five minutes audit

The report checker in the [worked example](worked-example.md) catches row 5 and a step log that disagrees with its header; the rest need the walk.

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Warm profile | Header shows "continue reading" or a stored theme to a "newcomer" | Playwright MCP keeps a persistent profile by default | Start the MCP with `--isolated`, or a new browser context per walk | `localStorage.length === 0` and `document.cookie === ""` before the first step |
| Author's shortcut | Fewer steps than a stranger takes; topic reached by typing its URL | The walker knows where things are | Every move after the entry is a click or a read on the page; only the declared cold link is typed | The step log has no typed URL except the declared cold entry |
| One width scored | Phone-only steps missing (menu toggle, figure below two sections) | Walk done at 1440 only, or both walks merged into one log | Log each width; state which walk the score comes from | The report names the width of its step log and lists the other width's extra steps |
| Start action below the fold | "Clear in 5 seconds" scored 2 from the desk view | Hero fits at 1440, not at 390 | Score five-second clarity at 390 too | At 390 x 844, the primary action's `getBoundingClientRect().bottom` is at most `innerHeight` |
| Row skipped or rescaled | "Onboarding measured" marked N/A and the score scaled to 20 | A row felt unfair for a static site | Score all ten rows as written | Ten integer rows, 0 to 2, summing to the stated score (checker) |
| Dead link on the default path | A deep-dive or menu link opens a 404 | Planned pages rendered as links | Planned pages are quiet text, not links | Every `a[href]` on the entry pages answers 200: `curl -s -o /dev/null -w "%{http_code}" <url>` per link |
| Aha moment is a feature | "The site has walkthroughs"; nothing to time against | Aha written about the product, not the reader | One sentence of what the newcomer has done or understood | The last logged step is the one where that sentence becomes true |
| Reading time left out | TTV in seconds that no one could read the page in | Only clicks timed | Log every read as its own step with its time | Each screen of text the walker passed has a `read` row with time above 0 |
| Target reported as reached | "18/20" in the handoff before any re-walk | Fix list scored instead of walked | Re-walk after the fixes; that walk is a new report | The header's Current line has its own step log; target and current differ until a re-walk |
| Cold inner page without context | Inner page opened from a link starts mid-story | Page written for readers arriving from the menu | One opening sentence and the main visual on first screen | Fresh context, open the inner URL at 390: `h1` and the first paragraph are inside the viewport |
