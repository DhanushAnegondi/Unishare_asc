# How we built it

How the components, diagrams and figures of the source project were made, and what went wrong. Source: the
data-engineering teaching site, 2026-11-25 to 2026-11-27. Examples in brackets are from that project; the method is general.

## Pipeline from request to approved component

1. Read the user's reference material first (prototypes, linked sites, praised screenshots). A supplied prototype is the specification: port it, propose changes only as a question.
2. Inventory the prototypes: component ids, exact tokens with file:line, shots. (`docs/component-inventory.md`)
3. Write the decision before the code. Each design choice gets a block: situation, the agent default (option A), at least two other options, chosen, why, rejected because, timeless or fashion, laws applied, a check, status. A block with fewer than three options is not decided.
4. Give each component and each view its own ticket, fixture, tests and dev-only lab route. A page composes only approved components. A change request names one component and view and reruns only that ticket.
5. Build the unit, then write tests that try to break it, see each fail against broken code (saved), then pass. List each in a catalog.
6. Build light theme first. Approve it. Dark is the second pass. Tokens never drawn in light are derived (alias, or share along a colour segment) and marked provisional until approved on the lab route.
7. Render, then look. Drive the real page through Playwright MCP at 1440 and 390 wide, capture mid-move frames and 4x close-ups of joints. A passing run is not a look.
8. Review once per batch, in parallel, three seats: facts, code and tests, design and reader. One fix pass by a fresh worker. Gate rerun. Commit only when the user says.
9. Log the decision, the prompt and the screenshot in the taste folder; rerun the history extractor.
10. After a section: full suites once, a live verification pass, the first-five-minutes audit (16 of 20), one final design gate on the strongest model with a fixed shot list (about 30 shots), a run report.

Get a readable page in front of the user early. The project built a lab of copied parts (pills, code blocks) before any concept page existed; the user stopped it. Gates serve the page.

## Roles (the source project's rule)

- Rote work (ledger assembly, screenshot runs, structural checks), building and fixing, testing and review, and specs and plans were separate roles; a spec writer never builds. Which model runs a role is the session's choice.
- One final design gate per section, never used to build.
- At most 3 file-disjoint workers per wave, own ports and build dirs per worker, no two suites or database builds at once.
- A worker that needs files outside its brief returns `needs_input`; it does not widen its scope.
- Brief a worker in about 5 lines that point at one playbook folder. Rules live in one place; a rule changes there only.

## Tools and how they were used

- **stack-diagram skill**: architecture diagrams with official logos, as HTML, PNG or a React component. Used for question-page architecture and as the logo source. In practice the production boards were drawn by the site's own board components on the same logos; the skill's output was the reference, not the runtime.
- **hairline** (`@lucasmarkes/hairline` package, skills `hairline-create`, `hairline-adopt`): small isometric line figures that answer the pointer, delivered as one self-contained HTML file. Mapped its strokes to the site's tokens in a wrapper component. A study figure was judged by script (validator, frame, read-out, console, flicker) and by eye; version 1 failed both.
- **archify** and **archify-pr**: stepped walkthroughs and one-page explainers from a llms.txt install. Judged too plain for the site; kept for internal docs and restyled when used.
- **Playwright MCP**: the only way an agent claims a UI fact. Used for parity shots, mid-move frames, computed styles, contrast on pixels, scroll width at 390. Committed regression specs stay `@playwright/test` files.
- **agent-browser** (and Firecrawl as fallback): read official docs and inspiration pages as text; read a UI kit's page in a real browser before recording "not verified" (three of seven kit sites returned 403 or client-rendered nothing to a plain fetch).
- **Emil Kowalski skills, motion-design (LottieFiles), unslop-design, first-five-minutes-audit, taste-keeper**: motion design and review, choreography, the slop budget, the onboarding audit, the taste record.
- **Registries**: `npx shadcn@latest add` for skiper40, Bklit charts and Watermelon; `npx motion-primitives@latest add`. Run `--help` first; installers wrote files outside `src/` and 32 skills into a global folder.

## Method for connectors and motion

- Measure a reference, do not describe it: record durations, curves and staggers as numbers (the identity study took a brand note and a library's own inspiration page apart this way).
- Keep the rules, replace the material with the product's own objects. Build, look, say exactly what is wrong, write each correction as a rule that can reject the next piece.
- Thread connector: one cubic, flat at both ports, `k = (x1 - x0) / 2`; 1.5 px, round caps; hollow port dots; re-plug in 950 ms with the control point 120 ms behind. Pure functions first, then the component, then one pausable clock.
- Item easing `cubic-bezier(.45,.05,.35,1)` on travel: the library curve covers most of the path in the first third and makes the label unreadable.
- Two clocks: a discrete choice on a timed curve; a pointer position on a spring. Delay by distance from the chosen item, never index order.
- Judge motion from mid-move frames. Hit-test the rest pose, not the pose on screen (stops hover flicker).
- Static view: a fixed token set (paper, ink, header blue, code blue, wire blue, highlight), 1.25 px ink outline, filled band headers, orthogonal arrows in that style; sampled from the user's reference images, then tuned beside them.

## Lessons: mistakes that recurred

Each row: what happened, cause, rule that now prevents it.

| Mistake | Cause | Rule |
|---|---|---|
| Blunt connectors, then forced S waves with big heads (twice, 2026-11-26 and 11-27); a new board drew them again | Rule never reached the next brief; a "no ruled line" test was met by forcing a bend | Every page brief states connectors are threads from one module; test asserts the shape the eye sees; every board shot judged on lines and labels |
| Passing tests, broken look: a nonexistent utility class gave square chips; a decision table rendered as raw pipes | Tests asserted helpers or labels, not the render | Every ticket and review looks at the composite; a build check rejects literal markdown in built HTML |
| Walkthrough was text boxes under a static drawing | Tests checked text, not travel | Check each actor connected, each mover travels, each pointer drawn, from mid-move shots; assert event order against the capture |
| Reversed commit order in an animation passed tests | Stage tests did not assert order | Stage tests assert event order against the captured trace; a mutation swaps two steps and must fail |
| Tests passed while the command a person runs was broken (twice in one wave) | Tests exercised helpers, not entry points | One test per entry point, with its default input and each error exit |
| A test for "variant B shows B" passed when B equalled A | Same value in both fixtures | Assert a value that differs; the mutation check finds it |
| Zero-run loops: a loop over links that never ran | Empty collection | Assert the count found is above zero before looping |
| Stuck in fix, verify, re-review loops while pages waited | Review treated as repeatable | One review round per batch, builder checks its own fix, full suites at phase end, minor findings listed as open |
| Rules scattered and partly copied into each brief; project agents not used | Leads wrote fresh prompts | One playbook folder, briefs point at it; use the project's own agents |
| "One review round" read as fewer reviews | Ambiguous wording | Every review runs once, in parallel, then one fix pass |
| Provenance lines on screen; header off centre | Rule lived in a project file, not checked against the user's taste | A string test over all site source; header position judged by measured position, not only overlap |
| SQL comments, short forms and duplicate text on screen | Content written for the author | Shown code goes through one formatter; no abbreviation on a control; one fact once per screen |
| Guessed tool repo ("hairline") and dark-first default | Planned on a guess | When the user names a tool without a link, or a default sets the whole look, ask before installing or planning |
| Planned a rendering arena and offered a smaller substitute for a supplied design | Treated a prototype as a suggestion | A supplied prototype is the specification |
| UX laws planned, then never enforced | A planned gate was not built and not reported | A planned gate not built is listed as open in every handoff until it runs |
| Compiled MDX kept an old plugin after a source edit | Bundler cache ignored the plugin file | Delete the build cache after any plugin change and assert the effect on the built page |
| Function exported from a client file called by a server component | Build-only failure; unit tests passed | Keep data and builders in a plain module; run the build, not only the tests |
| Server left on a lab port broke the next worker | No cleanup rule | Every brief that starts a server stops it by port and confirms the port is free |
| Copied skills carried the source project's paths | Copy without adaptation | Run an adapt-copy grep on every copied skill before first use |
| Two planners wrote two schemas and two layouts | Shared contracts left to each planner | The lead fixes schemas, paths, ids and slugs before a plan is split |
| Gates overran step budgets (34/35, 60/35) | Open-ended question and shot list | A gate gets a fixed shot list and a narrow question; judge the template before polishing three pages on it |
| Container capture passed once, then raced (`start` after `kill`) | Not repeatable | A capture that kills a container recreates it; a mutation rerun exposes races |
| Search piped into a delete | Convenience | Delete by explicit path; print the list first |
| 233 generic nodes fell back to one grey box; products grey at rest | Icon rule absent | Official colour logo per product, one role icon and colour per generic part, a test for zero fallbacks |
| Hover card too big for its content | Sized by default | Size to content; hide a control with no data behind it |

Fault classes by count, from the review files (most to least): process and tool errors (about 60), claim wider than its source (38), mechanism or safety flaws (37), board edge errors (32), dead code (24), weak tests (21), screen text contradicting the data (20). Automate the high counts first: an edge-rule test, a card-quote check, then evidence-label and number checks.

## What to copy into a new project

- One playbook folder; one taste folder with a decision log; one lessons file.
- The decision block with a checker script.
- The lab route per component, light then dark, shots at 1440 and 390.
- The three-seat single review round and the machine gate that runs beside it.
- A rule-id table (law, check, enforcer) so a reviewer can answer pass or fail per id.
