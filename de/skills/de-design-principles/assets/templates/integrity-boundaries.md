# Pipeline integrity worksheet: {{pipeline}}

Source and how a delete arrives: {{log, tombstone, key diff, or "does not" with the consumer limit}}
Cursor column: {{column}} Version column: {{column and why it rises per key across writers and re-inserts}}
Unit of commit and retry per sink: {{partition, interval, micro-batch, file set}}
Rebuild runtime measured: {{seconds from the job's storage, engine, date of input}} Freshness slack: {{SLA minus upstream arrival}}
Lookback: {{visibility bound and how it is enforced or measured}} Restatement window: {{days}}
Replay horizon: {{days of raw kept}} Idempotency key lifetime per side effect: {{days}}

| Crash point | State after crash | Retry behaviour | Outcome |
|---|---|---|---|
| {{point}} | {{state}} | {{retry}} | {{converges or loses what}} |

| Control total | Taken where | Compared when | Correction path and batch version |
|---|---|---|---|
| {{count, sum of column}} | {{source, inside the extract snapshot}} | {{after publish}} | {{run and batch version}} |

| Drill | Independently expected rows | Command | Evidence |
|---|---|---|---|
| Kill after first commit, retry | {{rows}} | {{command}} | unrun |
| Interleaved writers on one row | {{rows}} | {{command}} | unrun |
| Replay oldest batch after a delete | {{rows}} | {{command}} | unrun |
| Delete a key, insert it again | {{rows}} | {{command}} | unrun |
| Increment against rebuild, late row and delete | {{rows}} | {{command}} | unrun |
