---
name: First Five Minutes Clarity Audit
description: >-
  Use when building, launching, reviewing or improving any product, website,
  app, API, CLI, open-source repo or agent, to make trying it frictionless:
  audit the first five minutes of use, find every step that makes a newcomer
  quit, and produce a prioritized plan to cut time-to-value.
---
# First Five Minutes Clarity Audit

## Intent
When anyone can build the thing, the thing stops being the advantage. **How easy it is to try becomes the product.** Every extra step (install a Docker container, spin up a local database, read a setup guide, create an account, add an API key) is a reason for an early adopter to close the tab and never come back, because there is always something else to try right now.

Spend as much effort on the **first five minutes of use** as on the feature itself.

## Core concepts
- **Time to value (TTV):** the time from first contact (landing page, README, store listing) to the moment the user gets the core promised outcome themselves, their "aha" moment.
- **Friction step:** any action, wait, decision or piece of reading the user must get through before value. Each one is a drop-off point.
- **Clarity:** within seconds the user knows what it is, who it's for, what they'll get, and the single next action.
- **Default path:** the one zero-config route to value that works for most people. Everything else is optional.

## Rules (MUST)
1. **Value before commitment.** Show the core result before asking for sign-up, payment, an API key, install or config. Use a live demo, playground, sample data, guest mode or a hosted instance.
2. **One obvious next action.** Each screen or README section gets exactly one primary call to action. No choice paralysis on step one.
3. **Five-second clarity.** The hero or first lines must say what it is, who it's for and the outcome, in plain words, with no hype.
4. **Zero-config default.** Ship sensible defaults, so nothing needs editing to see it work. Configuration is opt-in.
5. **One-command or one-click start.** For dev tools, that's a single copy-paste command (`npx`, `pipx`, `uvx`, `brew`, a hosted URL, a "Deploy" button). No multi-step setup guide on the default path.
6. **No infrastructure to try it.** Don't require Docker, a local database, cloud accounts or GPUs just to evaluate. Use SQLite, in-memory, embedded or hosted alternatives for the trial path.
7. **Pre-filled, not empty.** Never open on a blank state. Ship sample data, templates or an example project so the first screen already shows value.
8. **Errors teach.** Every first-run error says what happened and the exact fix, and is caught early (preflight checks), not after ten minutes.
9. **Measure it.** Instrument TTV and the drop-off at each onboarding step. What isn't measured regresses.
10. **Re-audit on every release.** New features must not add steps to the default path.

## Procedure
1. **Define the aha moment.** In one sentence, name the core outcome a new user should experience, for example "sees their own data charted" or "gets a working API response".
2. **Walk the path as a stranger.** Start from a clean machine or incognito browser with no prior knowledge. Start from the real entry point (landing page, README, app store, docs). Time it.
3. **Log every step** in a table with these columns: # | Step | Type (read / click / type / install / wait / decide / sign-up / config) | Time (s) | Required? | Drop-off risk (H/M/L) | Why it exists.
4. **Score it**, using the scorecard below.
5. **Cut, defer or automate each step,** in this order:
   - **Delete** it if it isn't needed for the aha moment.
   - **Defer** it until after value (sign-up, billing, settings, integrations).
   - **Default** it (pre-fill, auto-detect, sensible config).
   - **Automate** it (script, one-liner, hosted version, deploy button).
   - **Explain** it in one line only if it must stay.
6. **Rewrite the entry point.** Above the fold, or in the first 10 lines of the README, put the one-line value proposition, a visual of the result, and the single start action.
7. **Re-walk** the new path, re-time it, and confirm TTV is under five minutes (ideally under one).
8. **Output the report** in the format below.

## Scorecard (0-2 each, 20 max)
| Check | 0 | 1 | 2 |
|---|---|---|---|
| Clear in 5 seconds | Confusing | Partly | Instantly clear |
| Steps to aha | >10 | 5-10 | <5 |
| Time to aha | >15 min | 5-15 min | <5 min |
| Try before sign-up | No | Partial | Full |
| Install or infra needed | Docker / DB / cloud | One install | None or hosted |
| Config before use | Required | Some | Zero |
| First screen | Empty | Sparse | Pre-filled value |
| Single primary CTA | Many | Two to three | One |
| First-run errors | Cryptic | Generic | Actionable |
| Onboarding measured | No | Partly | TTV and funnel tracked |

At 16 or more, ship. At 10 to 15, fix the high-risk steps first. Below 10, onboarding is the top priority, ahead of new features.

## Report format
```
## First Five Minutes Audit: <project>
Aha moment: <one sentence>
Current: <N> steps, <T> min, score <S>/20
Target:  <N'> steps, <T'> min, score <S'>/20

### Step log
<table>

### Top friction (ranked by drop-off risk x time)
1. <step>: <why it hurts> -> <delete/defer/default/automate> -> <specific fix>

### New default path
1. ...

### Rewritten entry point
<hero or README opening: value line, visual, single CTA>

### Metrics to add
- TTV, step completion funnel, first-run error rate
```

## Quick patterns by project type
- **Website or SaaS:** live demo or guest mode, sample workspace, social sign-in after value, one CTA in the hero.
- **Dev tool, CLI or library:** a one-line install and run in the README's first screen, a working example in 3 lines, a hosted playground.
- **Open-source app:** a hosted demo link, a one-click deploy, an SQLite or embedded DB default, with Docker optional rather than required.
- **API:** a test key or no-key sandbox, a copy-paste curl that returns real output, an interactive docs try-it.
- **AI agent or LLM app:** works with sample input immediately, a bring-your-own-key option deferred, preloaded example prompts, results streamed fast.
- **Mobile app:** core value before account creation, permissions asked in context rather than upfront.
