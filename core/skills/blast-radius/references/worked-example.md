# Worked example: multi-currency minor units in a payments pipeline

A throwaway repo built to exercise [SKILL.md](../SKILL.md): a Python loader writes `staging.payments` (Postgres), dbt models read it, a daily DAG runs the loader. The branch `feature/currency` changes `to_minor_units` to take a currency, adds a migration for a `currency` column, and passes the column through `stg_payments`. Rule numbers refer to SKILL.md.

## 1. Script draft (rule 1)

```
$ python3 -B scripts/blast_radius.py main
## Blast radius

Draft from `blast_radius.py`: base `main` (merge-base `f9cad560f3`), HEAD `2b18ee331e`, 3 file(s). ...

**Touches**
- migrations:
  - `migrations/V8__add_currency.sql` (A) - writes: staging.payments
- sql:
  - `models/staging/stg_payments.sql` (M) - reads: staging.payments
- python:
  - `src/payments/transform.py` (M) - symbols: CURRENCY_SCALE, SCALE_BY_CURRENCY, normalise, to_minor_units; removed: CURRENCY_SCALE

**Depends on it**
- table `staging.payments` from `migrations/V8__add_currency.sql`: `migrations/V7__create_payments.sql`, `sql/finance_export.sql`, `src/payments/loader.py`
- dbt model `stg_payments` from `models/staging/stg_payments.sql`: `models/marts/fct_daily_revenue.sql`
- `normalise` from `src/payments/transform.py`: `src/payments/loader.py`
- `to_minor_units` from `src/payments/transform.py`: `tests/test_transform.py`
- module `payments.transform` from `src/payments/transform.py`: `src/payments/loader.py`, `tests/test_transform.py`
- No references found for: `CURRENCY_SCALE`, `SCALE_BY_CURRENCY`

**Risk**: High (suggested) - migration migrations/V8__add_currency.sql. ...
exit=0
```

## 2. Confirming each hit and miss (rules 3 and 4)

| Draft line | Checked by | Finding |
|---|---|---|
| `to_minor_units` used by `tests/test_transform.py` | Read the call: `to_minor_units("1.25")` | Signature now needs `currency`: the test breaks. Any other caller would too. Fixed in this PR |
| `normalise` used by `loader.py` | Read `load()` | Calls `normalise(e)` per event; `event["currency"]` is now required, so an upstream event without it raises `KeyError` mid-batch |
| `loader.py` is an entry point? | `rg -n "payments.loader"` (one hop further) | `dags/payments_daily.py` imports `load`, schedule `0 6 * * *`: the daily job is a dependent the script did not list |
| `staging.payments` read by `sql/finance_export.sql` | Read it | Selects named columns, so a new nullable column is safe. It filters `amount_minor > 0` without currency: the export now mixes scales |
| `stg_payments` read by `fct_daily_revenue` | Read it | `sum(amount_minor)` across currencies adds JPY units to USD cents. This is the real defect of the change: revenue is wrong from the first mixed day |
| `CURRENCY_SCALE` removed, no references | `git grep -n -w CURRENCY_SCALE main` | Used only inside `transform.py` on the base: safe to remove |
| Consumers outside the repo | Repo has no exposures file | Unknown: finance dashboard owner to confirm what reads `fct_daily_revenue` |

## 3. Section as posted

```
## Blast radius
Touches: migrations/V8__add_currency.sql (adds nullable staging.payments.currency); src/payments/transform.py
  (to_minor_units(amount, currency), CURRENCY_SCALE removed); models/staging/stg_payments.sql (passes currency, defaults 'USD').
Depends on it: loader.py -> dags/payments_daily.py (daily 06:00); tests/test_transform.py (updated);
  sql/finance_export.sql and models/marts/fct_daily_revenue.sql (both sum or filter amount_minor without currency);
  unknown: consumers of fct_daily_revenue outside the repo (finance dashboard owner).
Data impact: additive column, no rewrite of existing rows (nullable, no default, metadata-only on Postgres).
  fct_daily_revenue must group by currency before this ships, or revenue mixes scales. Existing rows are all USD:
  `select count(*) from staging.payments where currency is null` = every row; no backfill needed beyond the 'USD' default.
Risk: High - schema migration plus a change in the meaning of amount_minor read by a revenue mart.
Rollback: deploy order expand -> code; rollback = revert the code commit (column stays, unused);
  down migration V8 drops the column only after the code revert is deployed.
Verified by: pytest tests/ (exit 0, 3 passed after the fix); migration applied and rolled back on postgres:17;
  fct_daily_revenue diff on a fixture with USD and JPY rows (see verification-gate).
```

## 4. What changed because of the section

The PR gained a `currency` group-by in `fct_daily_revenue` and in `finance_export.sql`, and a check in `normalise` that rejects an unknown currency with the event id in the message. Without the section the change reads as "add a column", which is Low risk; the dependents made it High.

Run in the session that wrote this file: the script against the throwaway repo (output above, trimmed where marked with `...`). The pytest, Postgres and diff lines in "Verified by" show the expected form; they were not run here.
