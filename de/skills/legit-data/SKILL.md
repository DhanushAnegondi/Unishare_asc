---
name: legit-data
description: Generate the datasets, table states, logs and metrics shown on this site so they are valid, internally consistent and reproducible, and capture real engine output for anything a simulator replays. Use when creating seed data, simulator traces, table snapshots, example rows or numbers for a concept or question page.
---

# Legit data

Rule from the user: data is generated here (not scraped, not copied), and it is properly valid data that is
easy to read and understand. Nothing on screen is typed by hand.

## Rules

1. One domain per case, stated in the spec (for example food-delivery orders). Entities, keys and grain are
   written with the `data-modeling` skill before any generator code.
2. A committed generator in `src/sdde/data/<case>.py` with a fixed seed produces the rows. Same seed, same bytes.
3. Small on purpose: about 300 rows per table at most, 5 to 12 rows visible in any one view. Scale numbers used
   in estimation sections are computed in the open from stated assumptions, never asserted.
4. Valid: types and units are right, timestamps are ordered (placed before picked up before delivered), foreign
   keys resolve, enumerations are closed sets, money has a currency and two decimals, ids look like real ids.
5. Imperfect where the lesson needs it: a duplicate, a late event, a null, a schema change. Each planted defect
   is listed in `data/<case>/DEFECTS.md` with the row id, so a reader can find it and a test can assert it.
6. Real engine output: when a page shows what an engine does (an Iceberg commit, a Delta log entry, a Kafka
   offset, a Spark plan, an Airflow DAG run), run that engine locally through a committed script and capture its
   files and output into `data/<case>/captured/`. The simulator replays the capture. If an engine cannot run
   locally, the page says the step is illustrated from the docs and cites the card (`official-docs-only`).
7. Names: people from a seeded name list covering several regions, no celebrity or real-company customer data,
   no real personal data.
8. Tests first (`tests/data/`): row counts, key uniqueness, referential integrity, ordering rules, planted defects
   present, generator determinism. See them fail before the generator exists.

## Done check

- `make data CASE=<case>` regenerates byte-identical output.
- `tests/data/test_<case>.py` is green and listed in `tests/CATALOG.md`.
- Every table shown on the site names its script and capture path in the page's "how this was made" panel.
