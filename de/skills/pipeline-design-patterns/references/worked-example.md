# Worked example: orders from Postgres into a silver table

Source: an `orders` table on Postgres 17.12 with a `notes` column large enough to be stored out of line. Target: `silver_orders`, one row per order. Every number below came from the commands shown, on Python 3.11, DuckDB 1.5.3, pyarrow and Postgres 17.12 with `wal_level = logical`.

## 1. Pick the extract

The source has a readable change log, so the first row of [patterns](patterns.md) applies: log position. The cursor columns were tested first, to show what each would lose.

| Candidate | Run | Result |
|---|---|---|
| `xmin` as cursor | `test_pg_xmin_cursor_misses_an_older_transaction_that_commits_later` | Order 1, inserted by a transaction that began first and committed last, was in neither the first nor the second extract; the table held 2 rows |
| `updated_at` with no lookback | `test_pg_reextracting_a_closed_window_finds_the_late_commit` | First read returned order 2 only; after the open transaction committed, the same window returned 1 and 2 |
| Log, slot created after the snapshot | `test_pg_slot_made_after_the_snapshot_misses_the_commit_between` | Target kept `placed`; the source held `cancelled` |
| Log, slot created before the snapshot | same test | Target `cancelled`, equal to the source |

## 2. Size a lookback, for the sources that only have a timestamp

```
python scripts/lookback_cost.py
```

```
changes 200000 over 168 h, longest stamp-to-commit gap 1200 s
| cadence min | lookback min | rows missed | rows read per run | changed per run | re-read factor | (cadence + lookback) / cadence |
|---|---|---|---|---|---|---|
| 60 | 0 | 126 | 1190 | 1190 | 1.00 | 1.00 |
| 60 | 5 | 26 | 1290 | 1190 | 1.08 | 1.08 |
| 60 | 30 | 0 | 1786 | 1190 | 1.50 | 1.50 |
| 60 | 4320 | 0 | 86952 | 1190 | 73.04 | 73.00 |
| 10 | 30 | 0 | 793 | 198 | 4.00 | 4.00 |
```

Decision: 30 minutes on an hourly run, the first arm above the 20-minute gap with zero rows missed. The 3-day arm also misses nothing and reads 73 times the changed rows.

## 3. Apply the change events

```
python scripts/cdc_apply_drill.py
python scripts/mutate.py
```

```
pass case_batches_converge
pass case_redelivery_is_a_noop
pass case_rebuild_from_bronze_equals_incremental
pass case_delete_then_older_update_stays_deleted
pass case_tie_on_event_time_goes_to_the_higher_log_position
pass case_reemitted_event_with_a_later_timestamp_does_not_win
pass case_moved_partition_offsets_do_not_order_events
pass case_placeholder_keeps_the_last_real_value
pass case_first_event_placeholder_is_marked_missing
pass case_undecodable_event_stops_the_partition
pass case_a_held_partition_fails_the_count_identity
pass case_report_counts_what_was_written_and_skipped
12 passed, 0 failed
```

```
killed order_by_event_time: FAIL case_tie_on_event_time_goes_to_the_higher_log_position
killed order_by_ts_then_lsn: FAIL case_reemitted_event_with_a_later_timestamp_does_not_win
killed order_by_offset: FAIL case_moved_partition_offsets_do_not_order_events
killed no_log_position_guard: FAIL case_delete_then_older_update_stays_deleted
killed placeholder_written: FAIL case_placeholder_keeps_the_last_real_value
killed placeholder_on_first_event: FAIL case_first_event_placeholder_is_marked_missing
killed quarantine_and_continue: FAIL case_undecodable_event_stops_the_partition
killed count_identity_unchecked: FAIL case_a_held_partition_fails_the_count_identity
killed ledger_on_name: FAIL case_corrected_redrop_replaces_the_first_drop
killed complete_when_present: FAIL case_partial_set_is_not_published
killed window_without_lookback: arms off the model
killed reads_uncommitted_rows: arms off the model
12 killed, 0 survived
```

The drill holds only the partition whose event cannot be decoded: the other partition's new key landed while the bad one stayed at its old state. File identity and completeness run in `scripts/file_ledger_drill.py`:

```
pass case_corrected_redrop_replaces_the_first_drop
pass case_same_file_dropped_twice_loads_once
pass case_partial_set_is_not_published
3 passed, 0 failed
```

What Postgres sent, read through `test_decoding`:

| Change | Decoded |
|---|---|
| `UPDATE orders SET status = 'shipped'` on a row with out-of-line `notes` | `status[text]:'shipped' notes[text]:unchanged-toast-datum`, no old key |
| Same update under `REPLICA IDENTITY FULL` | Old image holds the full `notes`; new image still `unchanged-toast-datum` |
| `ALTER TABLE orders ADD COLUMN channel text DEFAULT 'web'` on 2 rows | `BEGIN`, `COMMIT` and nothing else; both rows read `web` |
| One transaction inserting into `orders` and `lines` | Both rows under one xid |
| Three updates of one order, then an end-of-day `SELECT` | Three `UPDATE` rows decoded: `paid`, `packed`, `shipped`; the `SELECT` returned `shipped` only |
| 5,000 inserts while the slot was not read | 481,464 bytes written, 481,520 retained by the slot, `safe_wal_size` NULL, `max_slot_wal_keep_size = -1` |

## 4. Choose the write

| Arm | Run | Rows after, distinct keys |
|---|---|---|
| Merge pruned to `order_date >= 2026-11-01` | `test_merge_that_filters_target_partitions_inserts_a_second_row_for_the_key` | 3, 2 |
| Merge matching on `t.order_date = s.order_date` | same test | 3, 2 |
| Merge pruned from the minimum target date of the batch's keys | same test | 2, 2 |
| pyarrow overwrite of partitions in the batch | `test_overwrite_of_matching_partitions_leaves_an_emptied_partition_stale` | order 1 in `2026-11-20` and `2026-11-21` |
| Overwrite of old and new partitions of changed keys | same test | order 1 in `2026-11-21` only |

## 5. The same apply as a task

`tests/evals/data-engineering--pipeline-design-patterns/cdc-latest-state` seeds 276 events for 81 orders across a repartition from 6 to 12 partitions; 13 redelivered events carry a timestamp an hour after the last original. Ordering by `ts_ms DESC, kafka_offset DESC` got 41 of 74 live orders wrong, kept `cancelled` for order 1007, revived 3 deleted orders and left 38 rows holding the marker. Ordering by `ts_ms DESC, source_lsn DESC` still kept `cancelled` for order 1007, revived the same 3 deleted orders and got 3 of 74 wrong. Ordering by `source_lsn` with marker resolution matched all 74. The reference printed `events 276, orders 81, live 74, deleted 7, superseded 195`.

## Ran / did not run

Ran: every command and test named above, on this machine. Not run: slot invalidation at a `max_slot_wal_keep_size` cap (the setting is cluster-wide and the server is shared), MySQL binlog extraction, any Kafka broker or connector, merge-on-read on a table format, the 1x and 10x write-path timing on production volume.
