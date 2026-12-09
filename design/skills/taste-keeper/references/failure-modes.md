# Failure modes: taste keeper

The checker in the [worked example](worked-example.md) catches rows 1, 2 and 5 mechanically.

| Failure | Symptom | Cause | Guard | How to detect |
|---|---|---|---|---|
| Preference paraphrased | Later dispute over what the user asked; a tidied quote loses the point ("wants consistency") | Words summarised instead of copied | Copy the user's words with their typos, in quotes, dated | Every "Standing preferences" line matches `- YYYY-MM-DD "..."` (checker) |
| Source from memory | A decision cites a kit or site nobody opened this session | Step 2 skipped; the agent recalls the component | Open the exact component page; record the link and the date opened | Every Decisions source cell is a URL or a file path (checker) |
| Kit page read as empty | Source marked "not verified" or described wrongly | Plain fetch got 403 or a client-rendered shell (three of seven kit sites in the source project) | Open the page in a real browser (agent-browser, then Playwright) before recording | The source row names the tool that read it; a fetch that returned an error status or no body text is retried in a browser, not recorded |
| History deleted | An old decision disappears from `DESIGN.md` | Rewriting the section instead of striking a row | Strike and add "replaced by <date>" | `git diff -U0 DESIGN.md` shows no removed Decisions or preference line that is not re-added with "replaced by" |
| Decisions out of order | Newest decision at the bottom | Appended like a log | Insert at the top of the table | Dates are non-increasing (checker) |
| Shipped pages left on the old taste | A reversal is recorded but old pages still show greyscale logos or boxed cards | "Disagrees now" never filled | Name every shipped file that disagrees; open a task for each | `grep -rn` the replaced pattern (class, component name) across `src/` and compare with the files named in the preference line |
| Two taste records | Decisions written to both `DESIGN.md` and a `taste/` folder, and they drift | A second record started by another agent or copied project | One record per project; others point at it | `grep -rl '^## Decisions' --include='*.md' .` lists one file |
| Precedence inverted | An installed skill's default wins over the user's reference (hairline's "no words, no fills" applied to a working component) | Skills read as authority | User's prototypes and references, then their words, then sites, then skills | Each decision names its source tier; a skill-sourced pick where a user reference covers the same decision is a fail |
| Tool installed from a guess | Wrong repository installed for a tool the user named without a link (the hairline case) | Name matched to a guessed repo | Ask for the link before installing; record it in the sources list | Every sources row has a link the user gave or confirmed |
| User reference exempted from limits | A page carries 3 slop tells because a reference site had them | Treating the user's reference as a waiver | `unslop-design` limits apply at every precedence level | Run the `unslop-design` tell count on the page; more than 2 is a fail whatever the source |
| Fewer than three options | Decision block lists the agent default and one other | Step 3 read loosely | The agent default plus at least two other candidates, each with a source | Count option lines per decision block; under 3 fails |
