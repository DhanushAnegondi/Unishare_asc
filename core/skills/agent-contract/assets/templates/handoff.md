### Handoff: agent to lead

At most 15 lines, 300 characters each. One label per line, a label may repeat; an indented line continues the label above. More than fits goes to a file whose path you cite.

```text
Status: done | needs_input | blocked
Changed: <paths, or none>
Checks: `<command>` -> exit <n>, <counts> @ <revision>   (or: none run)
Test: <test> RED <the failing assertion> -> GREEN <counts>   (or: none, with why)
Problems noticed: <path:line and why it matters>   (or: none)
Open: <unverified scope, assumptions, next owner and action>   (or: none)
```

Checks hold only what ran. A claim with no command behind it goes under Open. A mutation check is a Test line.

## Good

```text
Status: done
Changed: sql/staging/stg_orders_upsert.sql, tests/test_load.py
Checks: `make check` -> exit 0, 5 passed @ 9e3cc36
Test: tests/test_load.py::test_row_at_watermark_in_a_later_batch RED assert [o1] == [o1, o2] -> GREEN 5 passed
Test: mutation ORDER BY DESC to ASC RED test_keeps_latest_version failed -> GREEN restored, 5 passed
Problems noticed: sql/staging/stg_refunds_upsert.sql:9 same > watermark bug
Problems noticed: scripts/backfill.py:14 DELETE built from a CLI argument
Open: refunds model not fixed, outside Owns; next: lead assigns stg_refunds_upsert.sql:9 the same fix
```

## Bad

```text
I looked at the pipeline and fixed the watermark bug. It was an interesting one: first I read the SQL, then the tests, then I changed > to >=.
Everything works now and looks good, the tests pass.
```
