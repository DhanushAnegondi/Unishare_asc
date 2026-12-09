# Worked example: walkthrough of a duplicate-key gate run

Spec: [assets/dedup-gate.json](../assets/dedup-gate.json). Every value in it comes from the capture below.

## Input situation

A reviewer asks how last night's merge of `stg_orders` into `orders` handled a key that arrived twice. They want
to step through it, not read a log. The gate is four SQL statements; the run is reproducible locally.

## Decisions

| Decision | Options weighed | Chosen, and the rule behind it |
|---|---|---|
| Tool | `archify` workflow, `block-diagram`, this skill | This skill: a run told one step at a time with its command and its output. `block-diagram` is one static figure; `archify` draws the workflow, not the captured values of one run. |
| Values | From the design doc; typed from memory; captured | Captured by rerunning the gate (Use step 1: real captured values; a value you do not have is left out). |
| Nodes | One per SQL statement (4); one per table (2); one per stage (4) | One per stage: `stg_orders`, `duplicate check`, `merge`, `orders`. Four boxes fit one row at desk width; every step lights exactly one. |
| Code shown | Full script; the statement of the step; none | The statement of the step, verbatim, in `code`. Output goes in `panels`, not in `text`. |

## Capture

```python
import sqlite3
con = sqlite3.connect(":memory:")
print("sqlite", sqlite3.sqlite_version)
con.executescript("""
CREATE TABLE stg_orders (order_id INTEGER, amount_cents INTEGER, loaded_at TEXT);
INSERT INTO stg_orders VALUES
 (101, 2500, '2026-11-28T02:00:01Z'), (102, 1200, '2026-11-28T02:00:01Z'),
 (103,  900, '2026-11-28T02:00:01Z'), (103,  950, '2026-11-28T02:04:12Z'),
 (104, 4100, '2026-11-28T02:04:12Z'), (105,  300, '2026-11-28T02:04:12Z');
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, amount_cents INTEGER, loaded_at TEXT);
""")
q1 = "SELECT COUNT(*) FROM stg_orders;"
q2 = "SELECT order_id, COUNT(*) AS n FROM stg_orders GROUP BY order_id HAVING n > 1;"
q3 = """INSERT INTO orders SELECT order_id, amount_cents, loaded_at FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY loaded_at DESC) AS rn
  FROM stg_orders) WHERE rn = 1;"""
q4 = "SELECT COUNT(*), SUM(amount_cents) FROM orders;"
q5 = "SELECT amount_cents, loaded_at FROM orders WHERE order_id = 103;"
for q in (q1, q2):
    print(q, "->", con.execute(q).fetchall())
con.execute(q3)
for q in (q4, q5):
    print(q, "->", con.execute(q).fetchall())
```

Window functions need SQLite 3.25+; the capture ran on 3.45.1. Output, kept as `capture.log`:

```text
sqlite 3.45.1
SELECT COUNT(*) FROM stg_orders; -> [(6,)]
SELECT order_id, COUNT(*) AS n FROM stg_orders GROUP BY order_id HAVING n > 1; -> [(103, 2)]
SELECT COUNT(*), SUM(amount_cents) FROM orders; -> [(5, 9050)]
SELECT amount_cents, loaded_at FROM orders WHERE order_id = 103; -> [(950, '2026-11-28T02:04:12Z')]
```

## Spec values traced to the log

| Step | Panel | Log line |
|---|---|---|
| Count the staged rows | rows `6` | `[(6,)]` |
| Find keys that arrived twice | `order_id 103: 2 rows` | `[(103, 2)]` |
| Keep the latest row per key | winner `loaded_at 2026-11-28T02:04:12Z` | last line |
| Check the target | rows `5`, sum `9050`, order 103 `950` | `[(5, 9050)]`, last line |

No rounding (`9050`, not `9.05k`) and no unit added that the log does not print (`amount_cents`, not dollars).

## Build and check

```text
$ python3 scripts/build_whiteboard.py assets/dedup-gate.json out/dedup-gate.html     (exit 0, 6542 bytes)
```

Stepping the built page's own script in Node 22 against a stub DOM gave, per Next press:
`1 / 4` lights `stg_orders`, 1 panel; `2 / 4` lights `duplicate check`; `3 / 4` lights `merge`; `4 / 4` lights
`orders`, 3 panels; a fifth Next stays on `4 / 4`. Back and ArrowLeft step back; Reset returns to `1 / 4`; Play
shows Pause, runs to `4 / 4` and stops with the label back to Play.

Then the look (Use step 3), desk width and dark:

```bash
uv run --no-project --with playwright==1.65.2 python ../block-diagram/scripts/render_png.py \
  out/dedup-gate.html out/dedup-gate.png --selector main
uv run --no-project --with playwright==1.65.2 python ../block-diagram/scripts/render_png.py \
  out/dedup-gate.html out/dedup-gate-dark.png --selector main --theme dark
```

`render_png.py` renders at 1400 x 1000 only; the 390 wide look goes through `verify-ui`.

Checked: ran the capture with Python 3.13 / SQLite 3.45.1, `build_whiteboard.py` on the spec (exit 0), and the
page's script under Node 22 with a DOM stub through Next, Back, ArrowLeft, Reset and Play. PNG render not run
(Chromium not installed).
