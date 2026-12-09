# Quality rule registry: {{dataset}}

Owner and consumers: {{teams}}
Engines and versions: {{Postgres 17, MySQL 8.4}}; collation of code columns: {{utf8mb4_0900_bin, or the reason not}}; session `sql_mode`: {{holds STRICT_TRANS_TABLES}}
Constraints on the published table: {{PK, NOT NULL, CHECK, FK}}; keys the engine does not enforce and the query that proves each: {{list}}
Rule scope: {{load id or batch key set}}; publish transaction: {{delete the business date and the keys being inserted, insert, blocking rules, commit}}; business date: {{the load's, never cast from UTC}}
Independent baseline for reconciliation: {{extract manifest table, per load and currency}}
Empty batch means: {{valid zero, missing delivery, failure}}
Rejected rows: {{table, retention, who may read them}}

| Rule ID | Protects (consumer column or metric) | Failing-row query | Scope | Blocks or monitors | Threshold | Threshold derivation | Action and owner |
|---|---|---|---|---|---|---|---|
| {{id}} | {{column or metric}} | {{file}} | {{load id}} | {{blocks before publish / monitors after}} | {{value}} | {{backtest: method, bound, false alarms, planted drops missed, history days}} | {{fail, quarantine, alert; team}} |

| Fixture (clean batch plus one bad row) | Expected | Postgres | MySQL |
|---|---|---|---|
| Required column NULL, per column | {{row key}} | not run | not run |
| Scope column NULL | {{row key}} | not run | not run |
| Duplicate key in batch and across batches | {{key}} | not run | not run |
| Join to a dimension with two current rows | {{rows and measure before and after}} | not run | not run |
| Rerun on a tie loaded in two orders | {{same count and hash}} | not run | not run |

Waivers: {{rule id, owner, expiry}}
Publish decision and evidence: {{not run}}
