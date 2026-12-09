# Worked example: erasing customer 4417

The drill seeds 40 customers and 120 orders as three immutable raw files (2026-11-20 to 2026-11-22), rebuilds
`curated.db` and `rejects.db` from them, copies a dev clone and a snapshot dated 2026-11-25, and writes a log on
2026-11-27 with the subject's email in two lines. The request arrives 2026-11-29 with a 30-day deadline: 2026-12-29.
Each arm erases, refreshes the dev clone by file copy, then runs the next nightly rebuild, and the proof runs last.

Policy: raw kept 21 d, snapshots 28 d, logs 14 d. Subject 4417 holds 1 customer row, 2 valid orders and 1 rejected
order whose payload carries the email.

## Commands

```
python scripts/erasure_drill.py --arm delete --workdir <workdir>/delete
python scripts/erasure_drill.py --arm ledger-in-place --workdir <workdir>/ledger-in-place
python scripts/erasure_drill.py --arm ledger --workdir <workdir>/ledger
python scripts/erasure_drill.py --arm ledger --snapshot-retention-days 35 --workdir <workdir>/snap35
python scripts/retention_check.py assets/retention-policy.json --base <workdir>/ledger --today 2026-11-29
python scripts/retention_check.py assets/retention-policy.json --base <workdir>/ledger --today 2026-12-20
python scripts/erasure_proof.py assets/retention-policy.json --base <workdir>/ledger --subject 4417 --ident "Bruno Wu" --ident "bruno.wu@example.com" --requested 2026-11-29 --out <workdir>/proof-4417.md
```

## Output

The drill prints a verdict per store: `zero`, `expires <date>` (held until a date inside the deadline, and for raw
only when the ledger holds the subject), `recorded` for the ledger row, or `OPEN`. Before erasure (identical for
every arm):

```
  store                 rows  file_hits  held_until  verdict
  curated                  3          2  -           OPEN
  rejects                  1          1  -           OPEN
  dev_clone                3          2  -           OPEN
  snapshot 2026-11-25      3          2  2026-12-23  expires 2026-12-23
  raw                      4          5  2026-12-13  OPEN
  logs                     2          2  2026-12-11  expires 2026-12-11
  ledger                   0          0  -           OPEN
```

`--arm delete`, exit 1: the rebuild brought the subject back, and the clone copied after the delete holds the
identifiers on free pages.

```
  curated                  3          2  -           OPEN
  rejects                  1          1  -           OPEN
  dev_clone                0          2  -           OPEN
  snapshot 2026-11-25      3          2  2026-12-23  expires 2026-12-23
  raw                      4          5  2026-12-13  OPEN
  logs                     2          2  2026-12-11  expires 2026-12-11
  ledger                   0          0  -           OPEN
```

`--arm ledger-in-place`, exit 1: the ledger keeps curated clean through the rebuild; the clone still fails the byte scan.

```
  curated                  0          0  -           zero
  rejects                  0          0  -           zero
  dev_clone                0          2  -           OPEN
  snapshot 2026-11-25      3          2  2026-12-23  expires 2026-12-23
  raw                      4          5  2026-12-13  expires 2026-12-13
  logs                     2          2  2026-12-11  expires 2026-12-11
  ledger                   1          0  -           recorded
```

`--arm ledger`, exit 0:

```
  curated                  0          0  -           zero
  rejects                  0          0  -           zero
  dev_clone                0          0  -           zero
  snapshot 2026-11-25      3          2  2026-12-23  expires 2026-12-23
  raw                      4          5  2026-12-13  expires 2026-12-13
  logs                     2          2  2026-12-11  expires 2026-12-11
  ledger                   1          0  -           recorded
other customers (customers, orders, rejects): before (39, 116, 1), after (39, 116, 1)
```

The exit code is also 1 when the other customers' counts differ before and after.

`--arm ledger --snapshot-retention-days 35`, exit 1: `snapshot 2026-11-25  3  2  2026-12-30  OPEN`, one day past
the deadline. 35 d also exceeds the policy bound of 30 - 1 = 29 d.

Retention check on 2026-11-29, exit 0; on 2026-12-20, exit 1:

```
store           oldest       age_d limit_d  verdict
raw             2026-11-20      30      21  oldest 2026-11-20 is 30 d old, limit 21 d
curated.orders  2026-11-20      30     730  ok
rejects         2026-11-22      28      14  oldest 2026-11-22 is 28 d old, limit 14 d
snapshots       2026-11-25      25      28  ok
logs            2026-11-27      23      14  oldest 2026-11-27 is 23 d old, limit 14 d
```

## The proof file

`erasure_proof.py` reads the store table in `assets/retention-policy.json` (a store lists `tables` and the subject
column, or its files; a `ledger` entry names the erasure ledger) and writes the proof kept with the ledger. It holds
the subject key and counts, never an identifier. On the `ledger` workdir, exit 0:

```
| store | query | rows | identifier_bytes | held_until | verdict |
|---|---|---|---|---|---|
| raw | lines holding an identifier | 4 | 5 | 2026-12-13 | expires 2026-12-13 |
| curated.orders | select count(*) from customers where customer_id = 4417; select count(*) from orders where customer_id = 4417 | 0 | 0 | - | zero |
| rejects | select count(*) from rejects where customer_id = 4417 | 0 | 0 | - | zero |
| snapshots 2026-11-25 | select count(*) from customers where customer_id = 4417; select count(*) from orders where customer_id = 4417 | 3 | 2 | 2026-12-23 | expires 2026-12-23 |
| logs | lines holding an identifier | 2 | 2 | 2026-12-11 | expires 2026-12-11 |
| ledger | select count(*) from erasure_ledger where customer_id = 4417 | 1 | 0 | - | recorded |
```

On the `delete` workdir the same command exits 1: raw, curated.orders, rejects and ledger read `OPEN`.

## Decision

| Arm | Curated rows after rebuild | Clone identifier bytes | Raw | Verdict |
|---|---|---|---|---|
| delete in curated | 3 | 2 | held, no ledger | out: resurrected |
| ledger, delete in place, clone by file copy | 0 | 2 | held under ledger until 2026-12-13 | out: clone leaks |
| ledger, rebuild to a new file, clone from it | 0 | 0 | held under ledger until 2026-12-13 | kept |

Expired-only stores are legal here because each held-until date (snapshot 2026-12-23, raw 2026-12-13, logs
2026-12-11) falls on or before 2026-12-29. A restore from the 2026-11-25 snapshot before 2026-12-23 brings the
subject back, so the restore runbook re-applies the ledger.

## Ran / did not run

- Ran: the commands above; `python -m pytest tests/de/test_data_governance.py` with 21 mutants of the three
  scripts, each killed; the Postgres repros on Postgres 17 (masking view with a leftover base grant, default
  privileges on a new table, one-hop against recursive lineage, lineage as owner and as a reader role, the deleted
  tuple in the heap page before and after vacuum).
- Did not run: a per-subject key arm (no key store here), MySQL grants, dead-letter topics, backups made by a backup
  tool.
