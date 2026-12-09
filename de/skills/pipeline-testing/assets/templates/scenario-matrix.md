# Test scenarios: <load name>

Write form: <replace interval | merge by key | append>. Delete contract: <how a source delete reaches the table>.
Grain and key: <one row per ...; primary key>. Interval: <lower bound inclusive, upper bound exclusive, zone>.
Order key: <version column, then every tie-break column>. Load-time columns: <names left out of comparisons>.
Production engines and session settings: <engine, version, settings>. Timestamp column type: <native, or text with the formats it admits>.

| Scenario | Fixture rows | Expected rows, written from the contract | Defect it catches | Mutant that proves it | Tier | Result |
|---|---|---|---|---|---|---|
| Rerun of one interval | <input> | <rows> | append without replace | <mutant id> | fast | <pass/fail, file> |
| Retry after a lost commit acknowledgement | <input> | <rows> | duplicate on retry | <mutant id> | fast | |
| Rows on both bounds | <at lower, last microsecond, at upper> | <rows> | closed or open bound | `boundary-*` | fast | |
| Tie, forward and reversed load | <two rows, equal version> | <winner> | dropped tie-break | `drop_tiebreak-*` | fast | |
| Tombstone in a later run | <insert, then delete> | <row gone> | delete not propagated | <mutant id> | fast | |
| Backfill with an untouched partition | <two partitions> | <rows; untouched load time equal> | delete without interval filter | <mutant id> | fast | |
| Fan-out per join | <one key, two parents> | <one row per grain key> | dropped join column | `drop_join_column-*` | fast | |
| Unknown bucket and wide value | <unmapped value, value over 32 bits> | <bucket, value> | changed default, narrow type | `coalesce_default-*` | engine | |
| Two runs at once | <one interval> | <rows of one run> | no primary key | <mutant id> | engine | |
| Session settings | none | <production settings> | fixture without production settings | <mutant id> | engine | |

Not applicable, with the reason: <scenario: reason>.
Mutation run: <command>, baseline <green>, killed <n> of <n>, survivors <id: missing fixture or equivalent, why>.
Counts: <passed, failed, skipped, "not run" per tier>.
