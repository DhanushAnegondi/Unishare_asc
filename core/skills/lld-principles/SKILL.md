---
name: lld-principles
description: "Low-level design of one module: interface first, ports and adapters, pure core, idempotent writes. Use before implementing a module."
---

# LLD principles for pipeline modules

Pipeline patterns: `pipeline-design-patterns`.

## Rules

1. Design deep modules (Ousterhout): small interface, much behavior behind it. Deletion test: if deleting the module only moves its code into one caller, it was a pass-through.
2. Write the interface first: signatures, data shapes, invariants, error modes, ordering constraints. Review before any body exists.
3. Hide information: a decision (file format, SQL dialect, retry policy, table layout) lives in exactly one module. Callers never see storage details.
4. Functional core, imperative shell: transforms are pure (data in, data out, no I/O, no clock, no globals); I/O lives in a thin shell. Every transform is testable with no mocks.
5. Sources and sinks are ports (`typing.Protocol`) with adapters (S3, Postgres, Kafka, in-memory fake). The core imports ports only, never adapters.
6. One adapter is a hypothetical seam; two is a real one. Add a Protocol only when a second implementation exists (an in-memory fake counts) or the boundary is an external system.
7. Inject clock, config, clients, and randomness through constructors or function arguments. No `datetime.now()`, `os.environ`, or client construction inside logic.
8. Prefer composition and functions over inheritance. Inheritance only for a framework-mandated base (Airflow operator, Pydantic model). Max one level of your own hierarchy.
9. Make illegal states unrepresentable: frozen dataclasses or Pydantic v2 models, `Enum`/`Literal` for closed sets, separate types per state (`RawEvent` vs `ValidEvent`), `NewType` for ids. Parse at the boundary once; the core receives valid types.
10. Explicit error model: one base exception per package (`PipelineError`), subclasses by recovery action (`RetryableError`, `DataContractError`, `ConfigError`). Raise at the boundary where the cause is known; never catch to log and continue; chain with `raise ... from e`.
11. Model any lifecycle (run, batch, load, backfill) as an explicit state machine: enum of states, a transition table, and rejection of invalid transitions. Persist state transitions, not just the end state.
12. Every operation that writes is idempotent: key it by (run logical date, partition, natural key); use overwrite-partition or merge, never blind append.
13. Concurrency model by workload: I/O-bound many calls: `asyncio` (3.11+ `TaskGroup`); blocking libs: thread pool; CPU-bound: process pool or push down to the engine; data-parallel: the engine (Spark, DuckDB, warehouse), not Python loops. Bound every pool and queue.
14. SOLID by outcome, not ritual: SRP = one reason to change per module; OCP via a new adapter, not a plugin framework; LSP matters for Protocol fakes (same errors, same ordering); ISP = narrow ports (`Reader`, `Writer`, not `Storage`); DIP = rule 5. Skip a principle that adds a single-implementation layer with no volatility.
15. Cap function parameters at 5 and public methods per class at 7; beyond that, group into a frozen config dataclass or split.

## Defaults

| Decision | Default | Deviate when |
|---|---|---|
| Data shape | `@dataclass(frozen=True, slots=True)` internal; Pydantic v2 at untrusted boundaries | Columnar bulk data: Arrow/Polars frames, validated by schema |
| Seam type | `typing.Protocol` | Shared behavior needed: small ABC |
| Config | One frozen settings object built at the entry point, passed down | |
| Time | `Clock` Protocol or a `now: datetime` argument; UTC, tz-aware | |
| Retry | At the adapter, bounded, exponential with jitter, only on `RetryableError` | Orchestrator-level retry for whole tasks |
| Errors | Exceptions; `Result` types only inside a hot loop with many expected failures | |
| Test seam | The public interface; in-memory fake adapter, not mock patching | |

## Red flags

| Smell | Check | Fix |
|---|---|---|
| Shallow module | Interface about as large as body | Merge into its caller or deepen |
| Pass-through layer | Method only forwards args | Delete it |
| God class | > 7 public methods or > 400 lines | Split by reason to change |
| Boolean flag params | `run(df, True, False)` | Separate functions or an enum/option object |
| Temporal coupling | Must call `a()` before `b()` | Single call, or a type that only exists after `a()` |
| Leaking storage details | Callers build paths, SQL, or partition keys | Move behind the port |
| Speculative generality | Hook/plugin/Protocol with one implementation and no external boundary | Delete until a second exists |
| Hidden I/O in a transform | `open`, `requests`, `now()` in pure code | Push to shell, inject |
| Stringly-typed state | `status == "done"` | Enum plus transition table |

## Patterns

```python
class Source(Protocol):           # port: narrow, owned by the core
    def read(self, window: Window) -> Iterable[RawRecord]: ...

def transform(rows: Iterable[RawRecord], rules: Rules) -> list[CleanRecord]:  # pure core
    ...

def run(src: Source, sink: Sink, rules: Rules, window: Window) -> RunResult:  # shell
    sink.write(window, transform(src.read(window), rules))
```

## LLD doc template

1. Purpose and boundary: one sentence, what is inside and outside.
2. Public signatures and data shapes (code block, no bodies).
3. Invariants and ordering constraints.
4. Sequence: caller -> module -> ports (`results-capture` for the diagram).
5. State machine: states, transitions, persisted where.
6. Error cases table: cause, exception type, retryable, who handles.
7. Idempotency key and re-run behavior.
8. Test seams: fakes needed, which tests cross which seam (`pipeline-testing`).
9. Rejected alternative design and why.

## Checklist

- [ ] Interface written and reviewed before implementation
- [ ] Deletion test passed; no pass-through layers
- [ ] Core transforms pure; all I/O, clock, config injected
- [ ] Each Protocol has two implementations or an external boundary
- [ ] Illegal states unrepresentable; parsing only at the boundary
- [ ] Error hierarchy defined; no bare `except`, no swallowed errors
- [ ] Lifecycles are explicit state machines
- [ ] Writes idempotent; re-run tested
- [ ] Concurrency choice justified; pools bounded
- [ ] No red-flag row matches

## Reusable resources

Adapting to a project: read [boundary guidance](references/module-boundaries.md), copy the [worksheet](assets/templates/module-boundaries.md) into its tracked artifacts with real inputs. Unrun checks stay unverified; project versions and constraints win.

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.

## Sources

Ousterhout, A Philosophy of Software Design; Feathers, Working Effectively with Legacy Code (seams); Gary Bernhardt, Boundaries (functional core, imperative shell); Cockburn, Hexagonal Architecture; Python typing docs (Protocol, PEP 544); PEP 654 and `asyncio.TaskGroup` (3.11+); Pydantic v2 docs.
