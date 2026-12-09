# Worked example: a partner feed short on a holiday, then a 45-day restatement

Rule numbers refer to [SKILL.md](../SKILL.md). Files: [ops_drill.py](../scripts/ops_drill.py),
[restate_drill.py](../scripts/restate_drill.py), [mutate.py](../scripts/mutate.py),
[recovery-runbook.md](../assets/recovery-runbook.md).

## Situation

`fct_partner_orders` loads three partner files a day, each listed in the partner's manifest with rows and a key
checksum. On 2026-11-26, Thanksgiving, two files landed and the run succeeded with 2,000 rows. `fulfilment-board`
(a dashboard) read the day at 06:20 and `crm-sync` (reverse ETL) at 06:30. The dataset is declared fail-closed:
readers query `v_fct_partner_orders`, which hides every day after `dataset_status.last_complete_date`.

Separately, an exchange-rate bug divided by the rate instead of multiplying for 45 days of `fct_orders`
(2026-10-15 to 2026-11-28). A rollup reads the fact incrementally, October is closed and its file was sent to
finance, and the live run reloads the newest 3 days on the deployed release every night.

## Run

```
$ python ${CLAUDE_SKILL_DIR}/scripts/ops_drill.py
incident: loaded 2000 of baseline 3000 (2 clean weeks, Thanksgiving), severity 1 from crm-sync, pinned in 0.02 ms, evidence evidence_615f6def 2000 rows, verified on attempt 1 by worker-a
lease: worker-a's write after its lease expired was refused, worker-b verified on attempt 2
re-send: part-2 re-sent with part-1's keys and a matching manifest wrote 3000 rows, 2000 keys; verify failed
freshness: fct_partner_orders complete only to 2026-11-27, expected 2026-11-28; a success on the 28th leaves the failed 27th a hole: fct_partner_orders complete only to 2026-11-27, expected 2026-11-29; unreadable run table: checker cannot read the run table: unable to open database file
signals: p95 remaining 95 min + 30 response pages below 125 min to deadline; 28 retries in 280 attempts against a baseline of 10 in 200 is a ticket, 14 is not
exit 0
```

The incident, in the order the drill runs it:

1. Completeness: 2,000 against a baseline of 3,000 from the same weekday over four weeks. The baseline leaves out
   2026-11-12 (incident INC-311, 1,210 rows) and 2026-10-29 (partner shutdown, 1,480 rows), so 2 weeks count. The
   manifest names `part-2.csv` as missing (rule 3).
2. Readers: the dashboard and `crm-sync`; the reverse-ETL push is the least reversible, so severity 1 (rule 2).
3. Pin: one update to `last_complete_date = 2026-11-25`; the view returns 0 rows for the bad day (rule 1).
4. Evidence: the 2,000 bad rows copied to `evidence_615f6def` before anything reruns (rule 4).
5. Claims refused, each without counting an attempt: `part-2.csv` missing; then re-sent with part-1's keys
   (`different keys`); then an unlisted `part-3.csv` (`not in manifest`); then a claim under release `v41` while
   the chunk is planned for `v42` (rule 5).
6. Claimed, written and verified on attempt 1: 3,000 rows, 3,000 keys; the pin moves to the 26th.

The lease scenario: worker-a claims, stalls past its 30-minute lease, worker-b takes the chunk at minute 31,
worker-a's write is refused inside its transaction and the partition stays empty until worker-b writes it.

```
$ python ${CLAUDE_SKILL_DIR}/scripts/restate_drill.py
backfill v2 then live run on v1: 3 days back on the old code, 2026-11-26 to 2026-11-28
fix deployed first: 0 wrong days, one code version; rollup on a day watermark re-read 0 days, 45 stale
rollup on a load watermark re-read 45 days, 0 stale; October correction: 17 days, net +662.55 USD against the sent file
running total rebuilt newest first: 44 of 45 days wrong; oldest first: 0
a reader during the 45-day restatement saw up to 2 code versions in place and 1 with shadow and swap
replay from raw after an erasure: o000 is back when only the fact was erased, absent when raw was erased first
exit 0
```

## Decisions

| Decision | Arms | Measured | Choice | Rule |
|---|---|---|---|---|
| Baseline | all runs; without incident runs and calendar days | 2,403 or 2,493; 3,000 | without | 3 |
| Manifest compare | file and rows; plus key checksum | re-sent file passes; refused | checksum | 3 |
| Claim | checks then update; one conditional update | preconditions inside, refusals leave attempt 0 | conditional update | 5 |
| Verify | rows; rows and distinct keys | 3,000 passes; 2,000 keys fails | rows and keys | 6 |
| Rewrite while readers read | in place, day by day; shadow table and one swap | a reader saw up to 2 code versions; 1 | shadow and swap | 1 |
| Backfill beside the live run | fix not deployed; deployed first | 3 days back on `v1`; 0 | deploy first | 7 |
| Dependent | day watermark; load-sequence watermark | 0 of 45 re-read; 45; one reloaded old day: 0, then 1 | load sequence | 8 |
| Order | newest first; oldest first, for a running total | 44 of 45 wrong; 0 | oldest first for state | 9 |
| Closed October | rewrite the sent file; delta file | the filed figures change; 17 delta rows | delta file | 10 |
| Replay after an erasure | erase the fact only; erase raw first | the subject is back; absent | raw first | 11 |
| Freshness | latest success; unbroken run of successes | success on the 28th hides a failed 27th: no alarm; alarm | unbroken run | 13 |

## Mutants

`mutate.py` applies 28 edits one at a time to copies of the two drills and runs each copy; a mutant is killed when
its copy fails an assertion.

```
$ python ${CLAUDE_SKILL_DIR}/scripts/mutate.py
claim ignores status: killed: AssertionError
claim ignores lease expiry: killed: AssertionError
claim ignores manifest gaps: killed: AssertionError
claim ignores evidence copy: killed: AssertionError
claim ignores code version: killed: AssertionError
write not fenced by owner and attempt: killed: AssertionError
verify counts rows only: killed: AssertionError
verify accepts any rows: killed: AssertionError
overwrite without delete: killed: AssertionError
manifest ignores key checksum: killed: AssertionError
manifest ignores extra files: killed: AssertionError
baseline includes incident runs: killed: AssertionError: (2000, 2403.3333333333335, 3, 'Thanksgiving')
baseline includes calendar days: killed: AssertionError: (2000, 2493.3333333333335, 3, 'Thanksgiving')
holiday not reported: killed: AssertionError: (2000, 3000.0, 2, None)
severity from the most reversible sink: killed: AssertionError: (2, [('fulfilment-board', 'dashboard'), ('crm-sync', 'reverse_etl')])
pin view ignores the pin: killed: AssertionError
freshness counts failed runs: killed: AssertionError: None
freshness skips a failed interval: killed: AssertionError: None
freshness fails open: killed: AttributeError: 'NoneType' object has no attribute 'startswith'
breach on the median: killed: AssertionError
ticket on any retry: killed: AssertionError
rollup on a day watermark: killed: AssertionError
live run without lookback: killed: AssertionError
restatement without delete: killed: AssertionError
staleness ignores amounts: killed: AssertionError: 0
running total ignores the day before: killed: AssertionError: (44, 44)
swap keeps the old rows: killed: AssertionError
erasure skips raw: killed: AssertionError
{"mutants": 28, "killed": 28, "not_killed": []}
exit 0
```

The first pass left `claim ignores manifest gaps` alive: the drill kept its evidence copy after the gap claims, so
the evidence precondition refused them first. Keeping the evidence before the claims killed it. The first pass of
`freshness skips a failed interval` also survived: it left `interval_end = date(c.day, '+1 day')` in place, so the
edit did not skip; replacing the whole condition killed it.

## Ran and did not run

- Ran: both drills and `mutate.py` on Python 3.11 with SQLite 3.40.1 and DuckDB 1.5.3; the eval in
  `tests/evals/data-engineering--pipeline-operations/fx-backfill`.
- Did not run: a warehouse's access history, snapshot expiry or vacuum against a held recovery point, an alerting
  tool, a scheduler running the live job.
