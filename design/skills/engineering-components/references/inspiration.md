# Inspiration and sources

The references behind the style. Links are those named in the source project's `taste/sources.md`, `taste/identity-study.md`,
`playbook/isometric.md`, `docs/install-map.md` and `docs/plan/09-motion.md`. Authority order: the user's own prototypes, then
the user's words, then the inspiration sites, then kits and skills. The slop limits apply to all of them.

## Figures and diagrams

| Source | Link | Borrow |
|---|---|---|
| Hairline | https://github.com/lucasmarkes/hairline (commit 034f4bf) | Isometric line figures that answer the pointer: grey line at rest, one bright mark, no fills, glows or shadows. Two skills (`hairline-create`, `hairline-adopt`), package `@lucasmarkes/hairline`, install `npx skills add lucasmarkes/hairline`. Took: the spring for a pointer (k 100, c 18, m 1), 700 ms on `(.32,.72,0,1)` for a choice, delay by distance (30 to 60 ms), hit-test the rest pose, read-out instead of words in the drawing, validator and look scripts. |
| Hairline site | https://hairline.lucasmarkes.com (also /inspo, /r/hairline.json) | The /inspo page shows how it was made: numbers, not adjectives. Took: hover .16 s on `(.23,1,.32,1)`, hover rules inside `@media (hover:hover)`. Left: the hero entrance. |
| Brand identity note (user's link) | http://sourcetms.com/notes/reaing-granolas-brand-identity | Method of taking a brand apart into numbers, keeping rules, swapping material, writing each correction as a rule. Not taken: collage look, three.js, photographs. |
| stack-diagram | skill, copied from the sibling project `data_modeling` | Cloud-style architecture diagrams with official tech logos, grouped containers, orthogonal arrows; HTML, PNG or React output. Use for interactive architecture with variant toggles. |
| Archify | https://archify.si (via its llms.txt; skills `archify`, `archify-pr`) | Stepped walkthroughs; focus a node and dim the rest; a visible current step with `aria-pressed` ticks. Plain by design: restyle or keep internal. Left: autoplay tour, glow, fade-up. |
| block-diagram, whiteboard | skills copied from `data_modeling` | Paper-style block figures; step-by-step run walkthroughs with Next, Back, Play. |
| Anatomy | https://github.com/wheresryan22/anatomy | Method only (MIT): explain an idea as a physical machine whose working is the idea; one pure model drives motion and read-out; parts list before geometry; paint back to front; zoom to 4x on every joint. Not installed; four-tone solids conflict with line-first. |

## Motion

| Source | Link | Borrow |
|---|---|---|
| Emil Kowalski skills | `npx skills@latest add emilkowalski/skills` (commit 64eb3de) | 14 web skills: `emil-design-eng`, `animate`, `choreograph`, `animation-vocabulary`, `animation-performance`, `find-animation-opportunities`, `improve-animations`, `review-animations`, `remove-animations`, `gestures`, `break-ui`, `pick-ui-library`, `prototype`, `learn-taste`. Use for motion design and review, drag details, stress tests. Skipped as not web: `animate-expo`, `mobile-native`, `write-swift`, `apple-design`, `ask-sonner`, `ask-emil`. |
| LottieFiles motion-design | `npx skills add LottieFiles/motion-design-skill` (commit d77a9fc) | Choreography, sequencing and a motion quality checklist. Project tokens and prototype motion win over its ambient layers, overshoot and personality durations. |
| Motion Primitives | https://motion-primitives.com | First choice for interface motion (user: "so damn good"): text reveal on captions, animated number, accordion shape (about 290 ms), sliding highlight (`animated-background`, https://motion-primitives.com/docs/animated-background). Install `npx motion-primitives@latest add <component>`. MIT. Left: morphing popovers, per-letter effects. |
| Skiper UI | https://skiper-ui.com | `skiper40` (CssLink, six CSS-only link hovers) is required (user: "this is must"). Free tier needs attribution on the colophon. Install `npx shadcn@latest add @skiper-ui/skiper40`. |
| Bklit UI | https://bklit.com/docs/components | Every chart: bar, line, area, funnel, sankey, heatmap, gauge, sparkline. MIT. Dim level .3 for non-focus. |
| Watermelon UI | https://ui.watermelon.sh | Fallback only when no prototype or kit has the block. Check /terms first. |
| React Bits Branched Menu | linked by the user for the side menu; URL not recorded in the files read | Trunk and branches menu with an accent path drawn to the current page. |

## Layout and listing style

| Source | Link | Borrow |
|---|---|---|
| astapable | https://astapable.com | Borderless card: one large media tile, caption row with small grey tags left, title and one sentence right. One grotesque at weight 600; near-white page (251,251,251), ink (28,28,28); one object given the first screen. Not: portfolio content, chat widget, music player, marquee. |
| behaviorai | https://behaviorai.eu | Pattern-library structure: product UI shown inside the card, title plus one category line, one black pill for the menu, a pattern card as an object with provenance. Not: its Inter-on-white look, scroll reveals, pulse. |
| Taste-skill | `npx skills add Leonxlnx/taste-skill` (commit d1a2bb4) | Layout, type and finish technique plus a checker script at the finish gate. Aimed at company landing pages, so limits come from the user's slop rules first. |

## Rules files from the user

| Source | Borrow |
|---|---|
| `AVOID_AI_SLOP_DESIGN.md` (user's file) | Budget of 2 of 20 tells per page, hard bans, 4-point grid, one radius scale, one accent. Skill `unslop-design`. |
| Unslop reel (18 fixes) | Same skill. |
| First Five Minutes Clarity Audit (user's file) | Newcomer friction audit, 16 of 20 to pass. Skill `first-five-minutes-audit`. |
| UX laws (ten) | Parkinson, serial position, Zeigarnik, selective attention, Jakob, peak-end, Miller, Hick, Fitts, similarity: each design decision names the laws it applies. |

## Looking and fetching tools

| Tool | Link or command | Use |
|---|---|---|
| Playwright MCP | `claude mcp add playwright npx @playwright/mcp@latest` | Every look at a page; computed styles; shots at 1440 and 390. |
| agent-browser | vercel-labs/agent-browser | First choice for reading docs and inspiration pages (user, 2026-11-27). |
| Firecrawl | MCP `https://mcp.firecrawl.dev/v2/mcp-oauth`, CLI `firecrawl-cli` | Fallback fetcher. |

## Engineering method (not taste)

| Source | Link | Role |
|---|---|---|
| pstack | https://github.com/cursor/plugins/tree/main/pstack (0.15.48) | Development framework: `/poteto-mode` playbooks, `interrogate`, `blast-radius`, `tdd`. |
| ponytail | https://github.com/DietrichGebert/ponytail (5.3.3) | Coding standard and `ponytail-review`. |
| Headroom | https://github.com/headroomlabs-ai/headroom | Not installed: it rewrites what agents read, which breaks verbatim quotes. |
| vgpu | https://vgpu.sh | Not installed; only if a 3D scene outgrows CSS and SVG isometric. |

## Not found in the sources read

- Emil Kowalski's own site or repo URL beyond the install command above.
- A URL for the LottieFiles skill beyond its install command.
- The motion reference named "reverse-engineering" (`taste/study/reverse-engineering.md`, RE rules 1 to 15) was cited but not read; the rules are used through `component-grammar.md`.
