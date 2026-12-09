# Feedback block and loop exit

Report a failing check, in handoffs and fix briefs, as feedback, not a verdict:

```text
FAILED:    tests/test_load.py::test_late_rows_loaded
EXPECTED:  3 rows in stg_orders after the second batch
SAW:       2 rows (src/orders_pipeline/load.py:41 drops updated_at == watermark)
FENCE:     sql/staging/stg_orders_upsert.sql, tests/test_load.py
DEAD ENDS: widened the watermark filter to >= (duplicates on rerun)
```

- `SAW` always carries `path:line`; `FENCE` lists the files the fixer may touch; `DEAD ENDS` lists what was already tried so it is not retried.
- At most 3 attempts per unit. The same `SAW` twice stops the loop at once.
- On stop, re-examine the premise (`principle-attack-the-premise`) and escalate with the current state, including the dead ends, instead of patching again. Dead ends go to `never` in `STATE.md`.
