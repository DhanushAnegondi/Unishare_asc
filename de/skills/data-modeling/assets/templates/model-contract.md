# Model contract: {{model}}

Grain: one row per {{event or entity}}, key {{columns, edit id and kind for an entry fact}}, {{as placed, edits arrive as reversal and rebook rows | overwritten to latest state}}.
Source grain proven by: {{source_grain output, date}}
Keys: {{durable business key}}; version key {{hash of business key and version start, 16 bytes | ordered key, hash unique}}
History: {{type 1 | half-open ranges, open end 9999-12-31}}; first version starts {{sentinel | first snapshot, facts before it to the inferred row}}
Business zone: {{zone}}, business date derived from {{UTC column}} at load

| Measure | Type and unit | Currency | Additivity | Rounding and remainder |
|---|---|---|---|---|
| {{column}} | {{bigint minor units | decimal(p, s)}} | {{column or fixed}} | {{additive | semi-additive over time | non-additive}} | {{rule}} |

## Consumer promise

| Promise | Value |
|---|---|
| Closed-period rule | {{a closed period keeps its published figure; edits after close land as rows recorded after the close}} |
| As-reported query | {{query returning the figure as published at a close}} |
| As-of query | {{query returning the current corrected figure}} |
| Restatement window | {{how far back an edit is accepted, measured from the edit log}} |
| Open questions | {{each value only the consumer can set, with who answers}} |
| Who is told of a restatement | {{consumer and channel}} |
| Reconciliation source | {{independent source total and its grain: day, currency}} |
| On a failed check | {{fail closed: no publish | fail open with a completeness row}} |
| Irreversible sinks | {{exports, payments or filings fed from this table}} |
| Sunset | {{date or condition, and the replacement}} |

## Evidence

| Invariant | Command | Result |
|---|---|---|
| Grain unique | `fact_grain` | unrun |
| No stale or orphan keys | `stale_key`, `orphan_key` | unrun |
| Closed periods unchanged | `closed_period_drift` | unrun |
| Rebuild reproduces itself | two builds, equal tables | unrun |
| Unknown and inferred share per load | `unknown_share` | unrun |
| Fork decisions | arms, metric, runs, winner | unrun |
