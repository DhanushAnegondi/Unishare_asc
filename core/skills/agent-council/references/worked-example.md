# Worked example: council on the `fct_orders` incremental strategy

One council round run to [SKILL.md](../SKILL.md). Protocol step and rule numbers refer to it. Project facts (ticket, contract bounds, run times) are this example's inputs; the spike numbers were produced by the script below.

## Why a council

Ticket ORD-212 asks the etl-developer to move `fct_orders` from a daily full refresh (38 min) to dbt `microbatch` (dbt Core 1.9+). The house default in `pipeline-design-patterns` for a large table with `updated_at` is "HWM + 3-day lookback + MERGE". A hand-off contradicting a default, with two options that both fit the spec, meets the "When" test. The panel comes from the roster row "Pipeline pattern".

## Council file: `scratch/orders-incremental/council/03-fct-orders-incremental.md`

Headings are demoted two levels here; in the file, positions, rebuttals and the decision are `##` sections (protocol steps 2-4).

### Council 03: Which incremental strategy builds `fct_orders` on Snowflake?
Status: decided
Context: ticket ORD-212; `pipeline-design-patterns` defaults; `contracts/orders.yaml` (grain one row per `order_id`, latest by `(updated_at, ingest_seq)`; source updates stop 30 days after `created_at`; arrivals up to 72 h late); `fct_order_events` already uses microbatch with `stg_order_events.event_time = updated_at`.
Constraints: hard: contract grain, data ready by 07:00 America/Los_Angeles, credits not above the current full refresh.
Rubric: correctness under late and out-of-order data 3, warehouse cost 2, backfill and retry ergonomics 2, reversibility 1. Grain violation disqualifies before scoring.
Panel: data-engineer, etl-developer, pipeline-tester (devil's advocate: pipeline-tester, against microbatch, the ticket's option)

#### Position: data-engineer
- Recommendation: A, `incremental_strategy: merge`, `unique_key: order_id`, source window `updated_at >= max(updated_at) - 3 days`, source deduplicated with `ROW_NUMBER()` before the merge.
- Options considered: A; B microbatch with `event_time: updated_at`; C microbatch with `event_time: created_at`.
- Scores (1-5): A correctness 4, cost 4, backfill 3, reversibility 4. B and C not scored.
- Risks: arrivals later than 3 days need a manual backfill (`inferred`); Snowflake rejects a MERGE whose source has two rows for one key while `ERROR_ON_NONDETERMINISTIC_MERGE` is true (`cited`: Snowflake MERGE docs), so the dedup is mandatory.
- Strongest argument for a rejected option: microbatch retries only failed batches with `dbt retry` (`cited`: dbt incremental microbatch docs).
- Confidence: medium.

#### Position: etl-developer
- Recommendation: C with `lookback: 30`, covering the contract's 30-day update horizon.
- Options considered: A, B, C.
- Scores: C correctness 5, cost 3, backfill 5, reversibility 4; A correctness 4, cost 4, backfill 3, reversibility 4.
- Risks: 31 batches per daily run (`inferred` runtime); B would duplicate orders that change across days (`inferred`).
- Strongest argument for a rejected option: MERGE touches only changed keys (`inferred`).
- Confidence: medium. Backfill is `dbt run --event-time-start ... --event-time-end ...` with no hand-written window (`cited`: dbt microbatch docs).

#### Position: pipeline-tester
- Recommendation: A, against microbatch as instructed.
- Options considered: A, B, C.
- Scores: A correctness 4, cost 4, backfill 3, reversibility 4; C correctness 5, cost 2, backfill 5, reversibility 4.
- Risks: B replaces whole batches keyed on `updated_at`, so an order updated on two days lives in two batches and gets two rows (`inferred`). A with `incremental_predicates` on `DBT_INTERNAL_DEST.updated_at` would miss the existing row of an old order updated today and insert a duplicate (`inferred`); a predicate is safe only on a column that never changes, such as `created_at`.
- Strongest argument for a rejected option: C needs no MERGE and no newer-than guard.
- Confidence: low until the grain claims are measured.

Lead note after round 1: positions agree on A versus C being close but rest on `inferred` grain claims. Rule 6: spike before round 2.

#### Spike (`measured`, SQLite 3.45, 1,000 orders, seed 7)

| Strategy | Horizon 6 days: duplicates / not latest / source rows read | Horizon 30 days: duplicates / not latest / source rows read |
|---|---|---|
| A merge, 3-day lookback | 0 / 0 / 9,572 | 0 / 0 / 9,881 |
| B batch on `updated_at`, lookback 1 | 1,264 / 1,264 / 4,823 | 1,439 / 1,439 / 4,950 |
| C batch on `created_at`, lookback 1 | 0 / 679 / 2,114 | 0 / 736 / 2,017 |
| C batch on `created_at`, lookback = horizon | 0 / 0 / 11,535 | 0 / 0 / 53,637 |

The spike delivers every version on its own day; it measures grain and read volume, not arrival lag or Snowflake credits.

#### Rebuttal: data-engineer
- Concedes: A's target-side MERGE cost is unmeasured; C at full lookback is as correct as A.
- Challenges: C reads 5.4 times A's source rows at the real 30-day horizon (`measured` proxy).
- Final vote: A.

#### Rebuttal: etl-developer
- Concedes: B is disqualified (`measured`: 1,264 duplicate rows).
- Challenges: rows read is a proxy; Snowflake prunes by `created_at` clustering (`inferred`).
- Final vote: C.

#### Rebuttal: pipeline-tester
- Concedes: C's correctness is 5 at full lookback.
- Challenges: microbatch filters each upstream `ref` by the upstream model's `event_time` (`cited`: dbt microbatch docs). `stg_order_events` has `event_time: updated_at` for `fct_order_events`, so C either changes that shared config or opts out with `ref('stg_order_events').render()` and scans all events in each of 31 batches. Cost for C drops to 1 (`inferred`, follows from the cited behavior).
- Final vote: A.

#### Decision
Split, 2 to 1. Scored on labelled evidence only; B disqualified by the grain constraint (`measured`).

| Criterion (weight) | A merge | C microbatch on `created_at`, lookback 30 |
|---|---|---|
| Correctness under late data (3) | 4: handles arrivals up to 3 days late, which covers the 72 h contract | 5: any arrival within the 30-day horizon |
| Warehouse cost (2) | 5: fewest source rows (`measured` proxy) | 1: 5.4 times the source rows before the `.render()` full scans (`measured` proxy plus `inferred`) |
| Backfill and retry (2) | 3 | 5 (`cited`) |
| Reversibility (1) | 4: full refresh in 38 min | 4: full refresh in 38 min |
| Weighted total | 32 | 31 |

- Choice: A. `merge` on `order_id`, 3-day source lookback, source deduplicated on `(updated_at DESC, ingest_seq DESC)`, newer-than guard in the merge condition, `incremental_predicates` on `DBT_INTERNAL_DEST.created_at >= dateadd(day, -45, current_date)` (30-day horizon plus margin), target clustered on `created_at`.
- Why: a one-point margin, so evidence quality decides (rule 4): A's cost score is measured, C's rests partly on inference. Equal correctness inside the contract, lowest measured read volume, and C's cost rests on a shared `event_time` it would have to change.
- Dissent: etl-developer. Microbatch backfills and retries are simpler; rows read is not credits.
- What would change our mind: more than 0.1% of events arriving later than 72 h in a week (`fct_orders_late_arrivals` monitor), or `stg_order_events` gaining a separate model keyed on `created_at`. Either reopens C with a Snowflake cost spike.

## Record and propagate (protocol steps 5 and 6)

No ADR: the choice is reversible by one 38-minute full refresh, so it fails the "hard to reverse" test; the council file is the record. Logged with `python3 scripts/log.py decision "fct_orders: merge with 3-day lookback, not microbatch" --task scratch/orders-incremental/council/03-fct-orders-incremental.md`. ORD-212 updated with a pointer to the decision. Tests added to the ticket from the pipeline-tester's risks: dedup with equal timestamps, backfill keeps newer state, predicate on `created_at` with an order created 40 days ago and updated today.

## Spike script

```python
"""Spike: a latest-state-per-order table built four ways over daily runs (SQLite).

Usage: python3 spike.py HORIZON  (max days between an order's creation and its last update)
"""
import random
import sqlite3
import sys

H = int(sys.argv[1])
DAYS = 21 + H

random.seed(7)
c = sqlite3.connect(":memory:")
c.execute("CREATE TABLE ev (order_id INT, status TEXT, day INT, seq INT, created INT)")
seq = 0
for o in range(1000):  # 1-4 versions per order; later versions up to H days after creation
    first = random.randint(0, 20)
    for k, status in enumerate(["placed", "paid", "shipped", "refunded"][: random.randint(1, 4)]):
        seq += 1
        day = first if k == 0 else first + random.randint(k, H)
        c.execute("INSERT INTO ev VALUES (?,?,?,?,?)", (o, status, day, seq, first))

PICK = """SELECT order_id, status, {col}, seq FROM (SELECT *, ROW_NUMBER() OVER
  (PARTITION BY order_id ORDER BY day DESC, seq DESC) rn FROM ev WHERE {where}) WHERE rn = 1"""
read = {"merge_lookback_3": 0, "batch_on_updated_lb_1": 0, "batch_on_created_lb_1": 0, f"batch_on_created_lb_{H}": 0}


def scanned(name, where, args):
    read[name] += c.execute(f"SELECT COUNT(*) FROM ev WHERE {where}", args).fetchone()[0]


c.execute("CREATE TABLE merge_lookback_3 (order_id INT PRIMARY KEY, status TEXT, day INT, seq INT)")
for name in list(read)[1:]:
    c.execute(f"CREATE TABLE {name} (order_id INT, status TEXT, day INT, seq INT)")
for d in range(DAYS):
    w = "day BETWEEN ? AND ?"
    scanned("merge_lookback_3", w, (d - 3, d))
    c.execute(f"INSERT INTO merge_lookback_3 {PICK.format(col='day', where=w)} ON CONFLICT(order_id) DO UPDATE "
              "SET status=excluded.status, day=excluded.day, seq=excluded.seq "
              "WHERE (excluded.day, excluded.seq) > (merge_lookback_3.day, merge_lookback_3.seq)", (d - 3, d))
    for name, col, lookback in (("batch_on_updated_lb_1", "day", 1), ("batch_on_created_lb_1", "created", 1),
                                (f"batch_on_created_lb_{H}", "created", H)):
        for bd in range(d - lookback, d + 1):  # microbatch-style: replace each batch whole
            w = f"{col} = ? AND day <= ?"
            scanned(name, w, (bd, d))
            c.execute(f"DELETE FROM {name} WHERE day = ?", (bd,))
            c.execute(f"INSERT INTO {name} {PICK.format(col=col, where=w)}", (bd, d))

truth = dict(c.execute(f"SELECT order_id, status FROM ({PICK.format(col='day', where='1')})").fetchall())
for name in read:
    rows, keys = c.execute(f"SELECT COUNT(*), COUNT(DISTINCT order_id) FROM {name}").fetchone()
    stale = sum(truth[o] != s for o, s in c.execute(f"SELECT order_id, status FROM {name}"))
    print(f"{name:22} rows={rows} duplicates={rows - keys} not_latest={stale} source_rows_read={read[name]}")
```

Checked: ran `python3 spike.py 6` and `python3 spike.py 30` (Python 3.13.18, SQLite 3.45.1); table values copied from that output; weighted totals recomputed with a one-line Python sum. Snowflake behavior not run.
