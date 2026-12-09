# Language notes: Python 3.10+ and TypeScript

How each pattern in [SKILL.md](../SKILL.md) looks when the language does part of the work. Both code blocks below were run on 2026-11-28: the Python one on 3.10 and 3.13, the TypeScript one on Node 22 with type stripping (`node file.ts`) and checked with `tsc --strict --noEmit` on TypeScript 5.9.3 and 7.0.2.

## Python

| Feature | Use it for | Watch out |
|---|---|---|
| `typing.Protocol` | Ports and strategy types: structural, so a fake needs no import of the port | Not checked at runtime unless `@runtime_checkable`, and then only method names, not signatures |
| `Callable[[A], B]` alias | A one-method strategy: a plain function is the simplest Strategy | Name the alias (`SourceReader`) so signatures read as roles |
| `@dataclass(frozen=True, slots=True)` | Values, typed config, events, commands | `slots=True` returns a new class: bare `super()` in its methods raises `TypeError` on 3.10-3.12 (fixed in 3.13); use `super(Cls, self)` there. Validate in `__post_init__`; derived fields need `object.__setattr__` |
| `functools.singledispatch` | Behaviour chosen by argument type across modules (render, serialize) without editing a central `if isinstance` chain | Dispatches on the first argument only; union annotations in `register` need 3.11+ |
| `match` (3.10+) | A closed set of variants handled in one place: the "try first" for Strategy and State | Capture patterns bind names: `case LIMIT:` matches anything; use `case Kind.LIMIT:` (a dotted name) |
| `enum.Enum` plus a dict | State machine transition tables | `StrEnum` is 3.11+; on 3.10 use `class S(str, Enum)` |
| `importlib.metadata.entry_points(group=...)` | A plugin factory where other packages add variants | Load at the composition root, not at import; reject duplicate names |

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import singledispatch
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float: ...


@dataclass(frozen=True, slots=True)
class Limit:
    price_cents: int


@dataclass(frozen=True, slots=True)
class Market:
    pass


Order = Limit | Market


def describe(order: Order) -> str:
    match order:
        case Limit(price_cents=p):
            return f"limit at {p}"
        case Market():
            return "market"


@singledispatch
def to_wire(order: object) -> dict[str, object]:
    raise TypeError(f"no wire format for {type(order).__name__}")


@to_wire.register
def _(order: Limit) -> dict[str, object]:
    return {"type": "limit", "price_cents": order.price_cents}


class Status(str, Enum):
    NEW = "new"
    FILLED = "filled"
    CANCELLED = "cancelled"


ALLOWED = {Status.NEW: {Status.FILLED, Status.CANCELLED}, Status.FILLED: set(), Status.CANCELLED: set()}


def transition(current: Status, target: Status) -> Status:
    if target not in ALLOWED[current]:
        raise ValueError(f"cannot go from {current.value} to {target.value}")
    return target


assert describe(Limit(100)) == "limit at 100" and describe(Market()) == "market"
assert to_wire(Limit(5)) == {"type": "limit", "price_cents": 5}
assert transition(Status.NEW, Status.FILLED) is Status.FILLED
```

`match` has no runtime exhaustiveness check: when a new member joins the union, the function above returns `None` at runtime, and only mypy or pyright reports the missing return. Add `case _: assert_never(order)` (`typing.assert_never`, 3.11+, or `typing_extensions` on 3.10) when the union will grow.

## TypeScript

| Feature | Use it for | Watch out |
|---|---|---|
| Discriminated union (`kind` literal) | Variants and states: the compiler forces every `switch` to handle a new member | Only with the `never` check in `default`; without it a new member falls through silently |
| `interface` | Ports; any object with the right shape satisfies it, so fakes are plain objects | Interfaces vanish at runtime: validate untrusted input with a schema at the boundary |
| `Record<Kind, Handler>` | Strategy registry keyed by a closed union: a missing key is a compile error | Use `Map` when keys are open (plugins) and check for duplicates |
| `readonly` and `as const` | Immutable config and values | Shallow only; nested objects need their own `readonly` |
| Class with constructor parameters | DI without a framework | Avoid parameter decorators and reflection containers until wiring is genuinely large |

```ts
type Source =
  | { kind: "csv"; path: string }
  | { kind: "http"; url: string; maxAttempts: number };

interface TextReader {
  read(location: string): string;
}

function describe(source: Source): string {
  switch (source.kind) {
    case "csv":
      return `csv ${source.path}`;
    case "http":
      return `http ${source.url} x${source.maxAttempts}`;
    default: {
      const unreachable: never = source;
      throw new Error(`unhandled source ${JSON.stringify(unreachable)}`);
    }
  }
}

const readers: Record<Source["kind"], (s: Source, io: TextReader) => string> = {
  csv: (s, io) => io.read(s.kind === "csv" ? s.path : ""),
  http: () => "[]",
};

const fakeIo: TextReader = { read: (location) => `contents of ${location}` };
const csv: Source = { kind: "csv", path: "orders.csv" };
if (describe(csv) !== "csv orders.csv") throw new Error("describe");
if (readers[csv.kind](csv, fakeIo) !== "contents of orders.csv") throw new Error("registry");
```

Adding `{ kind: "s3"; bucket: string }` to `Source` fails to compile in two places (checked): TS2322 on the `never` line and TS2741 on the `Record`. That is the point.

Sources (checked 2026-11-28): docs.python.org `dataclasses`, `functools`, `typing`; TypeScript Handbook, Narrowing.
