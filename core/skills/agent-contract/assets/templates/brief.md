### Brief: lead to agent

At most 12 lines, 300 characters each. One label per line; an indented line continues the label above.

```text
Goal: <one sentence: the behavior to deliver>
Root: <project root>
Owns: <paths the agent may edit>
Check: `<command>` -> <expected result>
Context: <path:line> "<the quoted line the agent needs>"
Return: handoff
Budget: <N> tool calls
Tier: <optional: Low | Standard | High and why>
```

Leave out: "read the whole X", background story, any rule the agent already preloads (contract, tests first, style).

## Good

```text
Goal: rows with updated_at equal to the watermark that arrive in a later batch load into stg_orders; reruns stay idempotent.
Root: ~/code/orders-pipeline
Owns: sql/staging/stg_orders_upsert.sql, tests/test_load.py
Check: `make check` -> exit 0
Context: sql/staging/stg_orders_upsert.sql:14 "WHERE r.updated_at > :watermark"
Context: done.md:22 "late data older than the watermark is out of scope"
Return: handoff
Budget: 40 tool calls
Tier: Standard, bug fix in one SQL model
```

## Bad

```text
Please look at the orders pipeline. Read the whole delivery loop skill, the README and every file under sql/ first.
We have had late-data trouble for weeks and the team thinks the watermark is wrong. Remember: write tests first, keep it simple.
Fix it and tell me what you did.
```
