---
name: engineering-components
description: "Entry point for visual work: which skill draws each diagram, icon, motion or UI, and DESIGN.md setup. Use before drawing, animating or designing."
---

# Engineering components

Rules come from building a teaching website and the user's corrections; read [requests](references/requests.md) before a project's first design decision.

## First time in a project

1. Find the project's design file (`DESIGN.md` or its taste notes). If none exists, create `DESIGN.md` with the universal rules from [requests](references/requests.md) and ask the user only what the rules cannot decide: accent colour, typeface, tone, reader.
2. Keep it current with `taste-keeper`; turn corrections into rules with `learn-taste`.
3. Build each component on its own route first, light then dark, approved before a page uses it. Pages compose approved components; a change request reruns only that component.

## Which skill does the job

| Job | Skill |
|---|---|
| Architecture or stack diagram with official logos, hover and click | `stack-diagram` |
| Workflow, sequence, data flow, state, ERD, timeline; one-page explainer | `archify` (`archify-pr` for a diff or PR) |
| Paper-style block diagram (boxes, layers, Nx bracket) | `block-diagram` |
| Step-by-step walkthrough with Next, Back, Play | `whiteboard` |
| Isometric line figure that answers the pointer | `hairline-create`; from an existing SVG `hairline-adopt` |
| Small topic, menu or node icon | `topic-icons` |
| New animation | `animate`; several elements together `choreograph` |
| Name a motion effect | `animation-vocabulary` |
| Motion feels janky | `animation-performance` |
| Motion review or audit | `review-animations`, `improve-animations`; too much motion `remove-animations`; missing motion `find-animation-opportunities` |
| Motion design principles, easing, timing | `motion-design` |
| Drag, swipe, sheets | `gestures` |
| Component polish and interaction detail | `emil-design-eng` |
| Compare several versions of a UI piece | `prototype` |
| Choose a UI library | `pick-ui-library` |
| Stress-test with worst-case data | `break-ui` |
| Anti-slop check before showing a page | `unslop-design` |
| Newcomer first-five-minutes audit | `first-five-minutes-audit` |
| Drive the built page like a reader and capture evidence | `verify-ui` |

Every skill in this table except `animate` and this plugin's own skills is a vendored copy that starts only from the user (`/name`), so its description costs no context. An agent that needs one reads `skills/<name>/SKILL.md` in this plugin and treats `${CLAUDE_SKILL_DIR}` in it as that folder.

Agents: `diagram-maker`, `motion-designer`, `design-reviewer` in this plugin; `ui-engineer` builds the UI.

## Rules that apply everywhere

- Taste comes from the design file and [requests](references/requests.md), never from an agent's default.
- Before a design choice, weigh at least two alternatives to your first pick and write why the chosen one wins.
- One accent colour, 4-point spacing, one radius scale. Motion only for state and interaction; respect `prefers-reduced-motion`.
- Diagrams use official product logos in their own colours; generic roles get one colour each; no grey placeholder boxes.
- No provenance or disclaimer text on pages. A data label (such as "simulation") stays where data is not from a real run.
- Render every diagram, figure and page to PNG and look at it before reporting; pages at desktop and phone width.
- Data on screen is real or arithmetic from stated assumptions; never invented output shown as captured.

Build order, testing and review follow `delivery-loop`. How the site was built and the mistakes not to repeat: [how we built it](references/how-we-built.md). Where the style comes from: [inspiration](references/inspiration.md). Third-party sources and licences: `THIRD_PARTY.md` at the plugin root.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
