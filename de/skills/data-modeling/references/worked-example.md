# Worked example: history, month close and two forks

Three runs on DuckDB 1.5.3 (system Python 3.11), each from a committed generator with a fixed seed, then the checks in
[checks.md](checks.md) on Postgres 17.12 and MySQL 8.4.13.

## History: first version, current flag, inferred key

`scripts/history_drill.py` generates 40 customers, CRM snapshots on the first of March to June 2026, and 301 orders
from 1 January to 30 June (5 without a customer, one placed exactly at a version boundary). Customer 38 enters the
CRM on 1 May; 39 and 40 never do. Facts before May load against the April dimension; the dimension is then rebuilt
with every snapshot and May to June facts load against it. Stored fact keys are never rewritten.

```
python scripts/history_drill.py
arm               facts  known_on_unknown  on_inferred  orphans  stale
snapshot-start      301                85           12        4      0
current-flag        301                 0           12        0     66
back-extended       301                 0           12        0      0
```

- `snapshot-start`: the first version starts at the first snapshot. 85 facts of customers the CRM knows sit on the
  global Unknown member, and the 4 facts of customer 38 loaded while it was inferred point at a key the rebuild no
  longer produces. Exit 1.
- `current-flag`: back-extended, but resolved on the open row: 66 facts carry a version whose range misses the order.
- `back-extended`: first versions and inferred members both start at 1900-01-01, keyed `md5_number(id | start)`, so
  customer 38's real first version takes the inferred row's key. The 12 inferred facts are customers 39 and 40.

## Month close: overwrite against reversal and rebook

`scripts/close_drill.py` generates 142 orders from 20 September to 10 November 2026 in UTC, 1 to 3 lines each in INR,
USD or JPY, and 31 edits between 25 October and 24 November, one exactly at the October close (3 November 12:00 UTC).
Business zone Asia/Kolkata. "Published at close" is the overwrite model built from the source as it stood at close.

```
python scripts/close_drill.py
currency  published_at_close  overwrite_rebuilt  reversal_as_closed  reversal_current
INR                 19742303           19707132            19742303          19707132
JPY                  1841962            1782567             1841962           1782567
USD                  1512855            1488957             1512855           1488957
lines in month 155, edited after close 6, lines a UTC cut puts in another month 7
```

Amounts are minor units (JPY exponent 0). 6 of 155 October lines (3.9%) were edited after close, and rebuilding the
overwrite model moved every currency's October. The reversal rows keep October as closed and give the corrected
figure from the same table.

## Forks

```
python scripts/fork_bench.py key
precompute load 716.28 ms cpu
  precomputed key    rows    2000000  cpu_ms median    49.75  runs [54.09, 46.58, 49.75]  output equal
  range join         rows    2000000  cpu_ms median    74.25  runs [90.31, 70.34, 74.25]  output equal
backdated correction on 1% of customers: stale keys 1019, re-resolve 75.61 ms cpu, stale after 0
  precomputed key    rows    2000000  cpu_ms median    59.55  runs [63.54, 59.55, 52.87]  output equal
  range join         rows    2000000  cpu_ms median    72.41  runs [68.88, 73.07, 72.41]  output equal

python scripts/fork_bench.py snapshot
  periodic snapshot  rows    7300000  cpu_ms median    56.93  runs [56.93, 51.77, 59.93]  output equal
  range table        rows     165904  cpu_ms median    72.90  runs [66.47, 72.9, 83.04]  output equal
```

CPU is the DuckDB profiler's `cpu_time`, threads 2, three runs after a warm-up.

| Fork | Arm | Measured | Verdict |
|---|---|---|---|
| Key | precomputed | 50 ms per query (runs 47 to 54); 716 ms load; 1,019 stale keys after a 1% correction until a 76 ms re-resolve | kept when the three-run ranges do not overlap and the top query runs far more often than corrections land |
| Key | range join | 74 ms per query (runs 70 to 90); nothing to re-resolve | kept on a tie, when corrections are frequent or the re-resolve step does not exist |
| History storage | periodic snapshot | 7.3M rows, 57 ms | out at this change rate: 44 times the rows for 16 ms |
| History storage | range table | 166k rows, 73 ms | kept |

## Container checks

`python -m pytest tests/de/test_data_modeling.py` with `DE_PG_DSN` and `DE_MYSQL_DSN` set runs every check on a clean
fixture and on one planted violation per check, on both engines. Recorded there: the Postgres exclusion constraint
refuses an overlapping version and MySQL accepts it (the `history_ranges` query is the guard); MySQL 8.4.13 accepts a
child row against an inline column `references` and rejects it against a table-level foreign key; `-7 / 2` (Postgres)
and `-7 div 2` (MySQL) are -3; ten 0.1 doubles do not sum to 1 on either engine. Boundary rows that pin the check texts: an
entry recorded exactly at `closed_at` counts toward the close, and a fact at the start of the next version is not stale.

## Ran / did not run

- Ran: the three commands above and the two forks at the scales shown; the test file natively (drills, forks, script and
  check mutants) and against both containers.
- Did not run: a warehouse engine, a semantic layer, dbt, an FX conversion, a bridge table.
