# User requests and corrections

Every design, diagram, icon, motion, component and process request the user made while building a
data-engineering teaching site (all dates below are 2026-11-xx). Each line is a rule,
then its source. Later dates win over earlier ones; reversals are marked "Reversal".

Tags: `[project]` = only makes sense for the data-engineering site. Untagged = universal.
Source paths are relative to the project these rules came from.

Precedence when rules disagree: the user's prototypes, then the user's words, then inspiration sites, then kits and skills.

## Diagrams

- Draw connectors as smooth threads: one soft curve, never blunt straight or right-angle runs. ("the lines are blunt but they need to be like thread", "threads man") (taste/taste.md D-ids, taste/decision-log.md DL-24, DL-T6, 2026-11-26)
- Give level boxes one slight arc, never a mirrored S wave or tidal wave; space them and keep arrowheads small. ("why are they too symmetric a tidal wave it has to be naturally connected") (taste/decision-log.md DL-ARR-1, 2026-11-27)
- Do not pass a test by forcing a bend: assert the shape the eye should see. (ledger/lessons.md, 2026-11-27)
- Use small solid arrowheads in the wire colour on the real end tangent; no big outlined heads. (taste/decision-log.md DL-ARR-1, 2026-11-27)
- Put a label beside its own line, reading in the arrow's direction, never on a tile. A request and its answer run as parallel arcs with the words outside. (playbook/ux-laws.md AR-4, AR-6)
- Draw every actor connected, every moving thing travelling, every pointer visible; check from mid-move shots, not rest poses. (ledger/lessons.md, 2026-11-26; playbook/ux-laws.md AR-10)
- Give every data arrow its real writer: no store-to-store edge, no arrow between two alternatives as if one feeds the other. (playbook/ux-laws.md AR-7, AR-8)
- Lay relationships out like the model: a star schema has the fact in the middle. (ledger/lessons.md, 2026-11-26) [project]
- Put an interactive architecture diagram with variant toggles beside the simulator on every question page; concept pages only with a stated reason. Static PNG rejected. (taste/taste.md D-15, 2026-11-25) [project]
- Offer a static view and an interactive view of the same facts, toggled; the user praised the pair ("the static , interactive is awesome ... please keep using that"). Keep both in sync. (taste/decision-log.md DL-08, DL-29, 2026-11-26)
- Make a static view for every topic in the style the user praised. ("generate similar type of images for every concept") (taste/decision-log.md DL-08, 2026-11-26) [project]
- Keep several images in one card, one idea each (table, transition, architecture, internals, output, extension); split a complex idea into tiles joined with no visible seam. (taste/decision-log.md DL-29, 2026-11-26) [project]
- Give a static image a caption-size title, never a page-size heading; previous and next live in the frame footer. (taste/decision-log.md DL-29)
- Show production architecture as a board on every concept and question page, drawing only the services the topic needs; the user approved the first and asked to spread it. ("everything looks good , yes you can spread to other pages as well") (taste/decision-log.md DL-39, 2026-11-26) [project]
- Show application parts on architectures (web app, API, database, cache, Lambda-style function), not only data tools. (memory/cdc-via-snowflake-streams-tasks, 2026-11-27) [project]
- Do not run whole architectures; draw them from official docs. Run an engine only for simple foundational concepts. (CLAUDE.md "legit-data" relaxation, 2026-11-26) [project]
- Add levels to a figure up to production scale (Kafka: partition, topic, broker, cluster) and a complexity toggle on every topic. ("we need to add complexity toggle as well for all the questions , topics") (taste/decision-log.md DL-14, taste/taste.md change log, 2026-11-26) [project]
- Offer a "preview data" option: pointing at an element shows what it holds and what it receives next, smoothly; off by default, current design kept. (taste/decision-log.md DL-28, 2026-11-26)
- Keep step controls in one place on every page and both views; one control row in the stage frame footer. (taste/decision-log.md DL-06; playbook/ux-laws.md JA-1)
- Make every meaning-carrying stroke at least 3:1 against its ground, light and dark. (playbook/ux-laws.md DS-6; taste/decision-log.md DL-30)
- Give a phone its own composition; do not shrink the desk drawing. Board text at least 9 px at 390 wide. (taste/decision-log.md DL-27; playbook/ux-laws.md SC-6, AR-11)

## Isometric figures (hairline)

- Draw isometric line figures with the hairline library (github.com/lucasmarkes/hairline) and its two skills. The assistant's guess `diagram-design` was wrong and removed. (taste/taste.md, 2026-11-25; ledger/lessons.md)
- Port the user's supplied 3D, eye-level and 2D views as given; a supplied prototype is the specification. Propose changes only as a question. (taste/taste.md D-17, ledger/lessons.md, 2026-11-25)
- Develop each view separately, one lab route and one ticket per view. ("keep them separate and their development separate, it would be easy to ask to change") (taste/taste.md, 2026-11-25)
- Show table or storage internals (how tables, metadata and files sit) in 3D, 2D and eye level, not as service architecture. (taste/taste.md change log, 2026-11-25) [project]
- Keep the user's partition-log line figure and give it levels, a complexity toggle and a smooth hover preview; add it beside the current views, not instead. (taste/taste.md change log, 2026-11-26) [project]
- Draw lines first: hairline outlines, fill only on what is live or current. (taste/taste.md prototypes reading)
- Give an isometric figure only where the reader must see placement or containment (files under metadata, offsets in a log); relations and decisions stay flat. (playbook/isometric.md section 3)
- Keep one lit part and dimmed parts at .25 to .3; one moving focus at a time; one named peak step. (playbook/isometric.md section 4)
- Use `vector-effect: non-scaling-stroke`; 2D is the default view at 390 when 3D labels fall under 9 px. (playbook/isometric.md) [project]
- Reversal: the user's references with words and data in the figure override hairline's "no words, no fills" rule for working components; hairline rules apply to emblems only. (taste/component-grammar.md disagreement table)
- Open, not decided: keep line-first over a four-tone solid look (anatomy repo) for figures. Line-first stands until the user answers. (playbook/isometric.md open questions) [project]

## Icons and logos

- Use official, coloured logos for every named product on every architecture, production board and preview, patterns pages included. (memory/official-colour-icons, 2026-11-27; playbook/ux-laws.md IC-1)
- Give each generic part (API, web app, database, cache, function, job, queue, store, alert, device, person) one curated colour icon; all APIs share one colour on every page. No grey boxes. ("universal color for all the APIs") (taste/decision-log.md DL-IC1, 2026-11-27)
- Never use a brand logo for something that is not that product; never invent a logo. (playbook/ux-laws.md IC-3)
- Use a product mark unaltered from its owner; where a mark fails contrast on white, use the owner's own alternate (Snowflake white bug on its Mid Blue), not a recolour. (taste/decision-log.md DL-IC2, 2026-11-27)
- Show marks in colour at rest, not greyscale until hover. Apply to old pages too. (memory/official-colour-icons)
- Give every menu topic a small icon: product marks for products, one distinct line glyph per concept; no two topics share one. (taste/decision-log.md DL-35, 2026-11-26) [project]
- Add a small icon badge to each static board header. (taste/decision-log.md DL-IC2)
- Reject colour-filled square badges for generic parts; they blur product against role. (taste/decision-log.md DL-IC1)

## Motion

- Do not make motion "AI paced": set each duration by what the reader must read, never by a library default. ("animations for the components not AI paced", "very smooth no rushed") (taste/decision-log.md DL-24, 2026-11-26)
- Use named clocks: state change 260 ms; a choice 700 ms; item travel 950 ms; view change 1000 ms; leave 550 ms; autoplay dwell = move length plus 1200 ms. (taste/component-grammar.md 1.3; docs/plan/09-motion.md)
- Keep nothing moving at rest; no loops, no idle tour, no page-enter, no scroll reveals, no card lift. (docs/plan/09-motion.md; agent-skills/AVOID_AI_SLOP_DESIGN.md tell 19)
- Animate only on a state change or a pointer or keyboard action. (docs/plan/09-motion.md decisions)
- Let a connector end follow its node every frame with a short lag so it bends like a thread; one pausable clock per stage. (docs/plan/12-visual-kit.md section 2)
- Send each captured event as its own item along a thread, once. Reversal: replaces "one packet per step". (docs/plan/12-visual-kit.md; taste/decision-log.md section 2)
- Run no spring on data that must land exactly; no overshoot. (taste/decision-log.md DL-24)
- Respect reduced motion: state changes, nothing travels; check by emulation, not by reading code. (taste/component-grammar.md C-21)
- Let `next` mid-step land the end state then start the next; back, reset and seek snap; never disable a control during motion. (taste/component-grammar.md C-09)
- Use the motion-primitives library as first choice for interface motion. ("so damn good for interfaces we use this as well") (taste/taste.md, 2026-11-25)
- Use skiper40 for links. ("this is must") Free tier needs attribution on the colophon. (taste/taste.md, 2026-11-25) [project]
- Use the LottieFiles motion-design skill for choreography; project tokens and prototype motion override it. (taste/taste.md D-19, 2026-11-25)
- Install and use the Emil Kowalski skills for motion review and polish (14 of 20 web ones). (taste/sources.md, taste/taste.md D-02)
- Animate the header's read count, progress and "Next up" once on change, never at rest. (playbook/ux-laws.md HD-3, 2026-11-27) [project]
- Reversal: archify was called "too plain" (2026-11-25); restyle its output or keep it for internal docs. (taste/taste.md)

## Components and layout

- Light UI first, finished and approved, then dark. Reversal of the assistant's dark-first default. (taste/taste.md D-12, 2026-11-25)
- Build UI only from the user's prototype components, not their page shells. (CLAUDE.md; taste/taste.md D-17)
- Build, test, review and approve every component and view on its own dev-only lab route; pages only compose approved components. A change request names one component and view. (taste/taste.md D-11, 2026-11-25; CLAUDE.md, 2026-11-26)
- Reversal: an earlier "use the components, not the UI" reading was clarified into the component lab the same day. (taste/taste.md, 2026-11-25)
- Get a readable page in front of the user early; components and gates serve the page, not the reverse. (ledger/lessons.md, 2026-11-25)
- Start small: one concept and one question first. ("i do not want to start big") (taste/taste.md, 2026-11-25) [project]
- Use borderless media-plus-caption listing cards; drop the boxed scenario card. ("i don't my box style") (taste/taste.md D-14, 2026-11-25)
- Show one topic list with a preview beside it; the card must not cover the list. (taste/decision-log.md DL-36, 2026-11-26) [project]
- Reversal: the hover preview shows the topic's model plus 3 to 5 lit process lines, no architecture and a small card. ("the card size is too big for the small info ... Just show the 3d model animation and some brief details") Supersedes DL-37. (taste/decision-log.md DL-J1, 2026-11-26) [project]
- Make the left menu a branched menu with a drawn path to the current page; the accordion was called outdated. (taste/decision-log.md DL-32, 2026-11-26)
- Make the shell boundaryless: one ground, no divider lines. (taste/decision-log.md DL-34, 2026-11-26)
- Keep navigation continuous between sections and minimal. ("continuous navigation between sections ... keep them minimal") (taste/decision-log.md DL-09, 2026-11-26)
- Add a glass capsule of four section groups in the header with a sliding highlight, adapted to the site's UI. Reversal of DL-33's "no topic links". (taste/decision-log.md DL-NAV1, 2026-11-26) [project]
- Centre the header navigation on the viewport; keep progress and "Next up" at the right with 24 px padding; never drop "Next up" first. (memory/no-disclaimers-centred-header; playbook/ux-laws.md HD-1, HD-2, 2026-11-27) [project]
- Header shows continue reading, n of N read with a bar, and next up; no topic links. Partly superseded by the capsule above. (taste/decision-log.md DL-33, 2026-11-26) [project]
- Put a small "deep dive" panel at the page's bottom right, closed on load, at most 10 links; no citation numbers or links in the body. (taste/decision-log.md DL-31, 2026-11-26) [project]
- Show built pages only; planned pages are quiet and not links. (taste/decision-log.md DL-26)
- Use one type scale and one spacing rule on every screen; hierarchy by size and weight. ("consistent across every screen , intentional type scale , spacing rules applied everywhere") (taste/foundations.md, 2026-11-26)
- Build on timeless foundations; label fashion as fashion; remove what does not help; do not overwhelm. (taste/foundations.md, taste/taste.md, 2026-11-26)
- Give every control a hit area of at least 24 x 24 px; pills 32 px high. (taste/decision-log.md DL-20, D-22)
- Mark a bordered pill as a control; static labels are plain mono text. (playbook/ux-laws.md SI-1)
- Size a card to its content; hide a control that has no data behind it. (playbook/ux-laws.md SC-4)
- Use two type voices: grotesque for titles and prose, monospace for anything the system would print. (taste/taste.md prototypes reading)
- Use one accent per tool or page. (taste/taste.md; playbook/ux-laws.md DS-1)
- Use charts from Bklit; links from skiper40; interface motion from Motion Primitives; Watermelon only as fallback. (taste/taste.md D-03) [project]
- Apply ten UX laws to every design decision: Parkinson, serial position, Zeigarnik, selective attention, Jakob, peak-end, Miller, Hick, Fitts, similarity. (taste/taste.md, 2026-11-26; taste/ux-laws.md)
- Hold the user's slop budget: at most 2 of 20 tells per page, no hard ban (purple gradient, glow, gradient text, emoji, stacked badges). (agent-skills/AVOID_AI_SLOP_DESIGN.md)
- Use a 4-point spacing grid, one radius scale, and at most two primary calls to action per view. (agent-skills/AVOID_AI_SLOP_DESIGN.md)
- Score at least 16 of 20 on the first-five-minutes audit before showing a page. (playbook/ux-laws.md DS-8)

## Copy on pages

- Show no provenance or disclaimer line ("Not captured: drawn from official docs", "not a run"). Say what the reader needs, nothing about how we know. (memory/no-disclaimers-centred-header; playbook/ux-laws.md TX-1, 2026-11-27)
- Keep a very small "simulated" label where rows are not from a run; confirm with the user before removing it. (playbook/ux-laws.md TX-1, SC-7)
- Reversal: CLAUDE.md once required "not captured" marks; the user's 2026-11-27 words win. (playbook/README.md conflicts 15)
- Never show SQL header comments, an unexplained short form such as "OBT", or the same text twice on one screen. (ledger/lessons.md, 2026-11-26) [project]
- Write the home page as one title and one plain sentence of purpose; leave out build counts. (taste/decision-log.md DL-07)
- Open each section with one sentence; at most 7 h2 per page; readout at most 3 lines. (playbook/ux-laws.md SP-4, HI-4, MI-3)
- Make the pages worth paying for: decision with two alternatives, two failure modes, scale arithmetic, real settings, interview follow-ups, one worked example. (playbook/quality-bar.md, 2026-11-27) [project]
- Use only official documentation for tool claims; every number on screen comes from a committed script. ("use only official documented notes", "not like slop data") (taste/taste.md, 2026-11-25) [project]
- Lead CDC and SCD content with Snowflake streams and tasks, not Debezium. (memory/cdc-via-snowflake-streams-tasks, 2026-11-27) [project]
- Put each fact once per screen. (ledger/lessons.md, 2026-11-26)

## Process

- Do not stick to the agent's stock decision: weigh at least two other options, name the source, log it in taste/. ("not just the first choice of the agents or LLM") (taste/taste.md; memory/design-decisions-not-defaults, 2026-11-26)
- Record every prompt, website and decision in the taste folder. (taste/taste.md, 2026-11-26)
- Name a tool's source when the user gives it; when the user names a tool without a link, ask before installing. (ledger/lessons.md, 2026-11-25)
- Look at pages through Playwright MCP; a passing test run is not a look. (taste/taste.md D-16; ledger/lessons.md, 2026-11-25)
- Ship pages, not verify loops: one review round per batch, fix real faults, list minor findings as open; tests still run. (memory/ship-pages-over-verify-loops, 2026-11-27)
- Use the project playbook and project agents; "one review round" means every review once, in parallel, then one fix pass, never fewer reviews. (memory/playbook-first-one-review-round, 2026-11-27)
- Search and read docs with agent-browser first; Firecrawl is the fallback. Reversal of Firecrawl-first. (memory/agent-browser-first, 2026-11-27)
- After Docker work, stop what you started without asking; leave other containers and distros running (`project-cleanup`). (memory/shut-down-docker-wsl, 2026-11-27)
- Do not install headroom, vgpu or the six non-web Emil skills. (taste/taste.md D-02, D-06, D-07) [project]
- Check global skill folders after any third-party installer; prefer project scope. (ledger/lessons.md, 2026-11-25)
- Turn a repeated reviewer finding into a script that runs before review. (playbook/errors-and-patterns.md automation order, 2026-11-27)
- Do not claim a gate that is not built; list it as open in every handoff. (ledger/lessons.md, 2026-11-26)
- Tests come before the code, each seen failing for the right reason; prove each test fails on deliberately broken code. Tests written after code are only for legacy characterisation and need a mutation check. Bug fixes reproduce the bug first. (agent-brain conversation, 2026-11-28)
- Catch defects while building, not in review rounds after it: small units, a fast check after each, builder self-review, one parallel review round. (agent-brain conversation, 2026-11-28; `delivery-loop`)
