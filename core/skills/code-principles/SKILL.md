---
name: code-principles
description: "Line-level code rules for any language: anti-slop bar, naming, errors, secrets, SQL parameters. Use when writing or reviewing code or SQL."
---

# Code principles (language-agnostic)

The bar: a principal engineer reviewing the diff can ask "why is this line here?" of any line and get a one-sentence answer. Code that cannot pass that question is slop, however tidy it looks.

## Anti-slop

1. Every line is answerable in one sentence to a reviewer: what it does and why the change needs it. No answer, delete the line.
2. No speculative generality: no interface with one implementation and no fake, no factory for one product, no plugin hook, config knob, flag or parameter nobody asked for. Build for the callers that exist.
3. No defensive code for impossible states: no `None` check on a value the type or constructor guarantees, no `try` around code that cannot raise that error, no re-validation past the boundary, no fallback default that hides a bug. State an invariant once, where the value is built.
4. No wrappers over wrappers: a function that only forwards, a class around a client that adds no policy (typing, retries, mapping), a re-export layer. Call the thing.
5. Names come from the domain (`settlement`, `late_fee`, `orders_loaded_count`), never from the pattern (`OrderProcessorFactory`) or filler (`data`, `tmp`, `handle`, `process`, `manager`, `helper`, `utils`). Booleans read as predicates; functions are verbs.
6. No comment that restates the code; a comment only for a why the code cannot show, one line. No docstring restating the signature, banners, changelog or author lines, no commented-out code. `shortcut: <limit>, <when to upgrade>` is allowed and kept.
   Good: `# vendor caps pages at 100 rows: loop until next_cursor is null`
   Bad: `# loop over the pages`
7. Smallest diff that fully solves the problem: no drive-by renames, reformatting or reordering. Prefer skip it > reuse existing code > stdlib > installed dependency > new code; deleting beats adding. A new dependency or abstraction needs a stated reason.
8. Complexity budget: functions under 40 lines at one level of abstraction, nesting at most 3 (guard clauses, early returns), at most 4 positional parameters (more becomes a value object or keyword-only), branches at most 10 per function. Over budget means split, never suppress the linter.
9. Match the codebase: its error types, logger, naming, layout and test style. A better convention is proposed in its own change, not smuggled into this one.
10. Duplicate the second occurrence, abstract on the third, and only if every copy changes for the same reason. Money and security logic: extract at the second.

## Correctness

11. Default to immutability: frozen values, new values instead of in-place edits, no mutated arguments, no module-level mutable state, no import-time side effects.
12. Fail fast with context: messages state expected, received and the record or run key, never the secret or PII value.
13. Never swallow errors: no empty `except`/`catch`. Catch only what you handle; otherwise propagate or re-raise with the cause chained.
14. Log with structure (JSON or key=value), one event per fact, with run id and dataset; no `print`, no logging in tight loops, no PII or secrets.
15. No magic numbers or strings: named constants or config with a unit. 0, 1 and "" are exempt.
16. Delete dead code, unused imports, parameters and stale flags in the same change.
17. Deterministic: inject clock and randomness; sort before iterating sets, external dicts or directory listings when order matters.
18. Validate at boundaries (files, APIs, queues, env, user input, other teams' tables) and trust validated internals.
19. Secrets from the environment or a secret manager, checked at startup; never in code, fixtures, logs, notebooks or history. Commit `.env.example` only.
20. Every SQL value is a bound parameter; identifiers come from an allowlist of constants. No string-built SQL.
21. Tests go through the public interface, are deterministic and independent, and fail for one reason. Write them first and see each fail (RED); a test written after the code needs a mutation check (`software-testing`).
22. Commit each green unit locally as `type(scope): summary`; push only when the user asks. One logical change per commit, named files staged, never `git add -A`.

## Defaults

| Decision | Default | Deviate when |
|---|---|---|
| Formatting and lint | Tool-enforced (ruff, sqlfluff), never debated in review | |
| Types | Every public signature annotated | Throwaway scripts under `scratch/` |
| Time | UTC, tz-aware, injected | Source mandates local time: convert at the boundary |
| Log format | JSON lines with `run_id`, `dataset`, `event` | Local debugging |

## Checklist

- [ ] Reread the diff as the reviewer: each line has its one-sentence reason; nothing added "just in case"
- [ ] No speculative abstraction, unused knob, forwarding wrapper or defensive check for an impossible state
- [ ] Names from the domain; no comment restates the code
- [ ] Within budget: under 40 lines, nesting 3 or less, 4 positional parameters or fewer; no suppressed complexity warnings
- [ ] No swallowed errors; messages carry context and no secrets or PII; structured logs only
- [ ] No dead code; clock injected; SQL parameterized
- [ ] Tests written first, each seen failing; lint, format and type checks pass
- [ ] Final reply leads with the outcome and ends with one line on anything skipped or unverified

To adapt to a project, read [change review guidance](references/change-review.md) and copy the [worksheet](assets/templates/change-review.md) into its tracked artifacts; unrun checks stay unverified. Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.
