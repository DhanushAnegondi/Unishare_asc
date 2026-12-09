# Extract and write path worksheet: {{source}} to {{table}}

Extract kind from the patterns table: {{log, file set, version, timestamp, API, snapshot}} Position column: {{column}}
Commit gap measured: {{longest commit time minus stamp, how measured}} Lookback: {{minutes}} Cadence: {{minutes}}
Re-read factor: {{(cadence + lookback) / cadence}} Rows missed in `lookback_cost.py` at that gap: {{count}}
Cursor advance: {{same transaction as the sink, or after it}}
Write path: {{merge, merge-on-read, overwrite}} Measured at 1x: {{runtime, files}} At 10x: {{runtime, files}}
Slot: {{created before the snapshot at position}} Cap: {{WAL bytes per hour times outage hours}} Alert at: {{bytes}}
Freshness: {{source lag}} + {{cadence}} + {{p95 run}} + {{publish}} + {{consumer cache}} = {{total}} against {{need}}

| Drill | Expected | Command | Result |
|---|---|---|---|
| Two events for one key, equal timestamp | Higher position wins | {{command}} | unrun |
| Redelivered older event stamped later | Higher position wins | {{command}} | unrun |
| Delete, then a redelivered older update | Key stays deleted | {{command}} | unrun |
| Update carrying the unchanged-value marker | Last real value kept | {{command}} | unrun |
| Events read, keys, live, deleted | events = keys + superseded; keys = live + deleted | {{command}} | unrun |
| Key whose partition column changed | One row | {{command}} | unrun |
| Commit during the snapshot | Present in the target | {{command}} | unrun |
| Delete during API paging or a corrected file re-drop | No row lost, corrected file loaded | {{command}} | unrun |
