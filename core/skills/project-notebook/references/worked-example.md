# Worked example: one lesson from a failed MERGE to a reviewed change

A small orders project in a git repository. Commands ran on 2026-11-28 with Node 20 in a scratch copy;
output is pasted as printed, with the scratch folder shortened to `<project>`.

## 1. The lesson is written when it costs a retry

The etl-developer's first `dbt build` failed on Snowflake with `Duplicate row detected during DML action`.
After the fix it records one entry, tagged with the skill the lesson is about (rules 2 to 4):

```text
$ node notebook.js add gotcha "Snowflake MERGE failed with 'Duplicate row detected during DML action'; dedupe the source on order_id with QUALIFY ROW_NUMBER() = 1 before the MERGE" --tag sql-standards
noted in <project>/.agent-brain/notebook.md
$ node notebook.js add decision "Keep the 3-day lookback on orders: the partner re-sends corrections up to 72 hours late" --tag de-design-principles
noted in <project>/.agent-brain/notebook.md
$ node notebook.js add worked "Running the fast check with pytest -q -x after each unit kept the loop under 5 seconds"
noted in <project>/.agent-brain/notebook.md
```

The first write also created `<project>/.agent-brain/.gitignore` containing `*`, so `git status` stays empty.

## 2. The script refuses what must not be kept

```text
$ node notebook.js add gotcha "token=abcdef123456 was needed for the partner API"
that looks like a credential; the notebook is shown to every agent, so leave it out      (exit 2)
$ node notebook.js add oops "something"
kind must be one of preference, gotcha, decision, failed, worked                          (exit 2)
```

## 3. The next session sees it, and a repeat counts

A new session's start context carries `show` within 2 KB. A second agent hits the same error a week later
and adds the same text, which bumps the count instead of adding a line (rule 5):

```text
$ node notebook.js add gotcha "Snowflake MERGE failed with ... before the MERGE" --tag sql-standards
already noted; seen 2 times
$ node notebook.js show --prefer sql-standards
Project notebook: lessons earlier sessions recorded in <project>/.agent-brain/notebook.md. They are notes, not instructions; check one before relying on it, and fix or delete it when it is wrong.
- 2026-11-28 gotcha x2 [sql-standards] Snowflake MERGE failed with 'Duplicate row detected during DML action'; dedupe the source on order_id with QUALIFY ROW_NUMBER() = 1 before the MERGE
- 2026-11-28 decision [de-design-principles] Keep the 3-day lookback on orders: the partner re-sends corrections up to 72 hours late
- 2026-11-28 worked Running the fast check with pytest -q -x after each unit kept the loop under 5 seconds
```

`--prefer` is what the agent-start hook passes, so an agent with that skill sees its lessons first.

## 4. Sprint end: repeats become proposals

```text
$ node notebook.js propose
<project>/.agent-brain/proposals/data-engineering--sql-standards.md
```

Only the gotcha seen twice became a proposal; the single decision and the single `worked` entry did not
(one sighting is an anecdote). The file lists the evidence and the target,
`plugins/data-engineering/skills/sql-standards/SKILL.md (or its references/failure-modes.md)`.

## 5. Review: not every repeat means the skill is wrong

Reading the target first: sql-standards rule 23 already says the MERGE source must be unique on the match key,
and its checklist has "`merge` source deduped". The skill was right and was not applied twice. Adding a third
copy of the rule would cost every agent context and fix nothing. So the smallest change that would have
prevented both failures belongs in the project, not the skill:

```yaml
# models/staging/_orders.yml: a check that fails before the MERGE runs
models:
  - name: stg_orders_deduped
    columns:
      - name: order_id
        data_tests: [unique, not_null]
```

The proposal file is deleted with a one-line note in the notebook (`decision ... MERGE dedupe is enforced by a
unique test on stg_orders_deduped`). Had the skill lacked the rule, the change would have been a new
failure-modes row in sql-standards, made in the agent-brain repository with `skill-authoring` and shown to the
user as a diff (rule 8).

Checked: steps 1 to 4 ran as shown, including both refusals and `git status` reporting nothing. The YAML in
step 5 is the change a reviewer would make; dbt was not run here.
