# Avoiding AI Slop Design

A rules file for any agent or person building a website or UI. Drop it into a project as `DESIGN_RULES.md`, or paste the prompt in Section 5 into your coding agent.

## 1. The core rule

> **One of these patterns on its own is fine. Stacking many of them together is what makes a site look obviously AI-generated.**

So this isn't a ban list. It's a **budget**: every pattern you use must be a deliberate choice for *this* brand, not a default. If you can't say why it's there, remove it.

**Budget:** use at most **2** of the tells in Section 2 on any one page, and none of the hard bans in Section 3.

## 2. The 20 tells of AI design slop

| # | Tell | What it looks like | Do this instead |
|---|---|---|---|
| 1 | Arrows on every button | `Deploy →`, `Explore ↗` on every CTA | Use an arrow only where it means "go somewhere" (an external link or next step). Plain labels everywhere else. |
| 2 | Little dots between words (interpuncts) | `macOS · Linux · Windows · MIT licensed` | Write a real sentence, or use a proper list or table. |
| 3 | Overusing eyebrows | A small all-caps label above every headline (`THE GAP`) | Eyebrows only where they add navigation context. Let the headline stand alone. |
| 4 | Cream backgrounds | An off-white page, often `#F4F1EA` | Pick the background from the brand palette: true white, a real brand tint, or dark. |
| 5 | One italic word in the headline | "Ship from the *shell.*" with one word in a colored italic serif | Emphasize with copy and hierarchy, not one decorated word. |
| 6 | Sparkle icons | ✨ on buttons, even ones that aren't AI features | Use icons that describe the action. No sparkles unless it really is an AI feature, and even then sparingly. |
| 7 | Everything in a card | Every block boxed, with glowing top edges | Use whitespace, alignment and dividers. Use cards only for repeated, comparable items. |
| 8 | The word "quiet" | "Four *quiet* rules", "quiet confidence" | Use concrete words that describe the product. |
| 9 | Numbered sections | Large hollow `01`, `02`, `03` above each section | Number only real sequences (actual steps). |
| 10 | Pulsing green dots | A "live" status dot, `48/48 NOMINAL` | Show status only if it's real and live data. |
| 11 | Blurry glows behind the hero | A diffuse gradient blob with no light source | A real product image or screenshot, or nothing. |
| 12 | Instrument Serif | AI's go-to italic display serif | Pick a typeface for the brand, and pair it deliberately. |
| 13 | Colored left borders | An orange-bar blockquote callout | Use callouts rarely, and style them to match the system. |
| 14 | Three icon cards in a row | "Declarative / Fast / Cross-platform", each with a generic icon | Show the feature working with a demo, screenshot or code, or write specific copy. |
| 15 | Pills above the headline | `v2.4 · Parallel sub-agents are here →` | Use one only for a real, current announcement, and remove it once it's stale. |
| 16 | The word "real" | "Real results", "real engineers" | Cut it. If it's real, show the evidence. |
| 17 | Made-up stats | `99.99% uptime`, `12B+ steps / month` that were never measured | Only measured, sourced numbers, or no numbers at all. |
| 18 | Two-word sentences | "One gateway. Every agent." | Write one clear sentence that says what it does and for whom. |
| 19 | Sections fading in on scroll | Every section slides up and fades in | Use motion only to signal interaction or state change. Respect `prefers-reduced-motion`. |
| 20 | Dithering | A retro pixel-noise effect on images | Use it only if it's core to the brand identity. |

## 3. Hard bans and fixes (the UNSLOP checklist)

Treat these as defaults to remove unless the brand explicitly calls for them.

**Visual**
1. No purple gradients.
2. No radial glows.
3. No gradient text.
4. No extra badges ("New", "Top Rated", "Eco-Friendly" stacked on cards).
5. No emojis in UI copy or buttons.
6. Use glass or blur effects sparingly, at most one element.

**Layout and system**

7. Use two primary CTAs at most per view.
8. Use one accent color.
9. Put all spacing on a **4-point grid** (4, 8, 12, 16, 24, 32, 48, 64).
10. Use **one corner radius scale**, applied consistently.
11. Use **type size and weight to show hierarchy**: one clear H1, then a clear step down.
12. Give the **main visual the most room**. Make it the focal point, not decoration.
13. Make every card **scannable**: title, one key fact, action. Nothing else.
14. Use motion only to **signal what's interactive**.

**Typography and copy**

15. Pick a **readable typeface** with high legibility at body sizes.
16. **Lead with benefits**: what the user gets, in their words.
17. **Swap hype for specifics**. Not "Transform your life ✨" but "Cordless lamps for bedside reading."
18. Use **premium, real assets**: real product photos or screenshots, or high-quality generated imagery, never stock filler.

**Before and after example**
- ❌ "Light That Feels Like Home — Designed To Inspire Every Moment ✨🔥" with three CTAs, a purple gradient and badge-stuffed cards.
- ✅ "Turn off the big light." / "Cordless lamps for cozy dinners, bedside reading, and the walk down the hall." with two CTAs, one accent color, and cards showing image, name and price only.

## 4. Self-review checklist (run before shipping)

- [ ] Count the Section 2 tells on each page. **2 or fewer?**
- [ ] No purple gradient, glow blob, gradient text or emoji?
- [ ] One accent color? One radius scale? Spacing on a 4-point grid?
- [ ] Two or fewer primary CTAs per view?
- [ ] Is every number on the page real and sourced?
- [ ] Does the headline say what it is and who it's for in plain words?
- [ ] Does every icon, badge, pill, animation and card have a reason you can state?
- [ ] Is the hero a real product visual, not decoration?
- [ ] Is motion limited to interactive cues, and does it respect `prefers-reduced-motion`?
- [ ] Would a designer guess "AI made this" in 3 seconds? If yes, find the stack and cut it.

## 5. Paste-in prompt for coding agents

```
You are building or editing UI. Follow these design rules strictly.

GOAL: The result must not look AI-generated. Every visual choice must be deliberate
for this brand; if you cannot justify an element, remove it.

HARD BANS (never use unless I explicitly ask):
- purple gradients, radial/blurry glow blobs, gradient text
- emojis or sparkle icons in UI, extra badges, made-up statistics
- the words "seamless", "elevate", "unleash"

LIMIT (max 2 per page total, only with a stated reason):
- the words "quiet" and "real", arrows on buttons, interpunct (·) lists, eyebrow labels, cream/off-white bg,
  single italic accent word, everything-in-cards, numbered 01/02 sections,
  pulsing status dots, Instrument Serif, colored left-border callouts,
  three-icon-card rows, announcement pills, two-word sentences,
  fade-in-on-scroll for every section, dithering

SYSTEM:
- one accent color; spacing on a 4pt grid; one corner-radius scale
- max 2 primary CTAs per view; clear type hierarchy (one H1)
- main visual gets the most space; cards = title + key fact + action
- motion only for interactive/state cues; respect prefers-reduced-motion
- readable typeface chosen for the brand

COPY:
- lead with the user benefit; specific, concrete, plain language; no hype
- full sentences that say what it is and who it's for
- only real, sourced numbers

BEFORE FINISHING: list every pattern from the LIMIT list you used and why.
If more than 2, remove the weakest until 2 or fewer remain.
```

## 6. Related
- First Five Minutes Clarity Audit skill: make the product easy to try, not just good-looking.
