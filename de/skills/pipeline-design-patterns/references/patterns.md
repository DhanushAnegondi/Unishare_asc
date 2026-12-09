# Extract and write patterns by requirement

Rule numbers refer to [SKILL.md](../SKILL.md). Read top down; the first row whose requirement the source meets wins.

| Requirement the source meets | Extract | Write | Delete path | What breaks it | Rule |
|---|---|---|---|---|---|
| Change log readable with a position per event | Slot or log reader, position stored with each row | Upsert guarded by position, or rebuild from landed events | Delete events | Slot created after the snapshot; placeholder written; ordering by timestamp or offset | 4, 5, 8, 9 |
| Producer drops immutable files with a manifest | Ledger on (path, size, checksum), set complete against the manifest | Append the file set, or overwrite its partitions | Producer sends a full key set or tombstone file | Name-keyed ledger; files present taken as complete | 10 |
| Per-row version that rises across writers | `>=` on (version, key) | Upsert guarded by version | Key diff of one snapshot | Version stamped at transaction start | 1 |
| Timestamp column only | `>=` on (stamp, key) from checkpoint minus lookback | Upsert, dedup on key | Key diff of one snapshot | Lookback below the commit gap | 2, 3 |
| Paged API | Keyset or snapshot token, last committed key stored | Upsert by key | Key diff of a full listing | Offset paging under concurrent deletes or inserts | 11 |
| Table small enough to read inside its interval | Full snapshot | Replace in one transaction | Absent from the snapshot | None of the above apply | `de-design-principles` rule 4 |

| Target change | Write | Guard |
|---|---|---|
| Few keys, files keep most rows | Merge | Prune from the minimum target value of the batch's keys (rule 6) |
| Whole partitions recomputed | Overwrite | Old and new partitions of every changed key (rule 7) |
| Ordered change stream | Apply by position | Stop the partition on an undecodable event (rule 12) |
| History needed | Keep every log event | Snapshot only where the source cannot replay (rule 13) |
