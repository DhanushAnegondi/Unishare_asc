---
name: design-patterns
description: "Whether an OOP pattern earns its place: the force, the simpler option, the overuse smell. Use when shaping or refactoring classes and seams."
---

# Design patterns: when they earn their place

The `software-engineer` agent preloads this skill. Ports, seams and lifecycles are in `lld-principles` (rules 5, 6, 11); naming and errors in `code-principles`; Python tooling in `python-standards`; CDC, MERGE and SCD2 in `pipeline-design-patterns`. Not repeated here.

## Rules

1. Name the force before the pattern: a second variant that exists today, a boundary that changes, a seam a test needs. No force, no pattern.
2. Try the simpler form first (a function, a dict of functions, a frozen dataclass, `match`). Promote it only when the simpler form breaks a rule in a sibling skill.
3. Refactor toward a pattern under characterization tests that pin current behaviour, quirks included. Fix a quirk in its own change, so a diff shows either structure or behaviour, never both.
4. One pattern per force. Each extra layer (a factory of builders of strategies) needs its own written force.
5. Build the object graph in one composition root (`main`, the app factory, the DAG file). Below it, objects receive collaborators; they never look them up.
6. Record each rejected pattern in the PR in one line, so review does not re-propose it.

## Decision table

| Pattern | Force that justifies it | Try first | Overuse smell |
|---|---|---|---|
| Strategy, registry or plugin factory | 3+ variants picked at runtime by name, or variants added by another team | `match`, or a dict of functions | Registry with one entry; strategies that differ only by a constant |
| Adapter, ports and adapters | An external system, or a second implementation (a fake counts) | Call the library in the shell | Adapter that forwards 1:1; a port shaped like the vendor SDK |
| Template Method versus composition | Fixed skeleton, 1-2 varying steps, and a framework mandates the base class | Pass the varying step as a function | Hooks overridden to no-op; `super()` chains |
| Repository and Unit of Work | Domain logic must run without the database, and several writes commit together | Functions that take a connection; one transaction context manager | A CRUD repository per table; a UoW around one write |
| Pipeline, Chain of Responsibility | Ordered steps, configured per run, each may stop or pass on | A list of functions folded over the input | A chain of one; steps that read each other's state |
| Decorator (retry, cache, timing) | The same cross-cutting policy on many calls | Inline it at the single call site | Stacked decorators whose order changes results (retry inside or outside the cache) |
| Observer, domain events | 2+ independent reactions to one fact, owned by different modules | A direct call | One subscriber; events used as request and reply; assumed ordering |
| Builder and typed config | Many optional fields with cross-field rules, or test-data builders | Frozen dataclass with defaults, `__post_init__` checks, `from_env` | A builder for 3 fields; `build()` that can return an invalid object |
| State machine | A lifecycle whose transitions have rules | An Enum plus a transition dict | State classes for 2 states with one transition |
| Null Object | Callers branch on `None` for a collaborator whose absence means "do nothing" | `X \| None` and one guard at the boundary | A null object that hides a real fault (missing config becomes a silent no-op) |
| Dependency injection, no framework | Tests need fakes; wiring differs per environment | Constructor or function parameters, wired in `main` | A container or service locator in a small codebase; a parameter threaded through 4 layers unused |

## Anti-patterns

| Anti-pattern | Detect | Fix |
|---|---|---|
| Speculative abstraction | ABC, Protocol or factory with one implementation, no external boundary, no fake | Inline it; bring it back with the second case |
| God class | > 7 public methods, > 400 lines, or method groups that share no fields | Split by reason to change |
| Singleton or global state | Module-level mutable object, `get_instance()`, client built at import | Build in `main`, pass in |
| Inheritance for reuse | Subclass made to reach a helper; more than one level of your own hierarchy | Extract a function or hold a collaborator |
| Interface with one implementation, no seam need | `IFoo` and `FooImpl` pairs | Delete the interface |
| Mixin soup | 3+ mixins, behaviour that depends on MRO, mixins reading each other's attributes | Composition: collaborators as fields |

Python (Protocol, `dataclass(frozen=True, slots=True)`, `functools.singledispatch`, `match`) and TypeScript (discriminated unions, interfaces): [language notes](references/language-notes.md).

## Checklist

- [ ] Each pattern names its force and the simpler form tried first
- [ ] Characterization tests pinned behaviour before the move; one was seen failing on a mutation
- [ ] Structure and behaviour changes are separate diffs
- [ ] Graph built in one composition root; no globals, no locator
- [ ] No anti-pattern row matches; rejected patterns listed in the PR

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.

## Sources

Checked 2026-11-28: docs.python.org (`typing`, `dataclasses`, `functools`, `importlib.metadata`), PEP 634; TypeScript Handbook, Narrowing. Books: Gamma et al., Design Patterns; Fowler, Refactoring (2nd ed.) and Patterns of Enterprise Application Architecture (Repository, Unit of Work); Feathers, Working Effectively with Legacy Code (characterization tests); Metz, "The Wrong Abstraction" (2016).
