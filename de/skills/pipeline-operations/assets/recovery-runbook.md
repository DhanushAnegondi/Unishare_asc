# Runbook: <alert name>

Owner: <team>    Severity: <rule 2: least reversible sink>    Dataset: <name>, <fail_closed | fail_open>
Meaning: <the symptom in one sentence>
Readers: <who reads it and how: table, dashboard, reverse ETL, partner file, regulatory>
Trigger: <metric, threshold, window; predicted breach = deadline - now < p95 remaining + response>

## Contain
1. Pin: `<the one update that moves last_complete_date>`; measured declare-to-pinned: <seconds, date of drill>
2. Readers of the bad interval: `<query over the read log>`
3. Pause maintenance that deletes recovery points: <snapshot expiry, vacuum>; retention left: <days>
4. No pin built: pause <the least reversible reader>; restate into a shadow table and swap in one transaction, or tell each reader the window

## Diagnose in order
1. <read-only command> -> <expected result>
2. Completeness against baseline and manifest: `<query>` -> <expected>

## Recover
Preconditions: evidence copy `<table>`, fix deployed as `<version>`, source retention covers `<range>`, raw erased first for any erased subject
Claim and run: `<backfill command>`; chunk `<size>`, order `<newest | oldest first>`
Stop when: <signal>
Never: rewrite a closed period; mark success past a failed check; rerun outside the run ledger

## Validate and close
Per chunk: rows and distinct keys equal planned; one code version per partition
Per-interval diff from the evidence copy: `<table>`; rows, before, after, delta
Dependents run in lineage order: `<list>`; each dependent's own job re-reads a reloaded old interval and equals a recomputation from its source
Correction sent for closed periods: `<file>`
Last rehearsed: <date and outcome>
