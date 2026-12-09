---
name: official-docs-only
description: Ground every technical claim about a tool or framework (Kafka, Spark, Iceberg, Delta Lake, Airflow, Flink, dbt, Postgres, cloud services) in its official documentation. Use before writing or reviewing any concept page, question page, diagram label, simulator behaviour or DAG on this site.
---

# Official docs only

The user's rule: tools and frameworks are explained from their official documentation, not from memory,
blogs or a model's paraphrase. A claim without a source card does not go on the site.

## Allowed sources

| Tool | Official source |
|---|---|
| Apache Kafka | kafka.apache.org/documentation, KIPs on cwiki.apache.org |
| Apache Spark | spark.apache.org/docs/latest |
| Apache Iceberg | iceberg.apache.org/docs/latest, iceberg.apache.org/spec, iceberg.apache.org/terms |
| Delta Lake | docs.delta.io, the protocol file in github.com/delta-io/delta (PROTOCOL.md) |
| Apache Avro, Parquet, ORC | avro.apache.org/docs, parquet.apache.org/docs, orc.apache.org |
| Apache Hudi | hudi.apache.org/docs (approved by the user 2026-11-28) |
| Apache Airflow | airflow.apache.org/docs |
| Apache Flink | nightlies.apache.org/flink |
| dbt | docs.getdbt.com |
| PostgreSQL | postgresql.org/docs |
| Debezium | debezium.io/documentation |
| Cloud services | the vendor's own docs site (docs.aws.amazon.com, cloud.google.com/docs, learn.microsoft.com, docs.snowflake.com, docs.databricks.com) |
| PyIceberg | py.iceberg.apache.org |
| DuckDB | duckdb.org/docs |
| uv | docs.astral.sh/uv |
| Docker | docs.docker.com |
| Next.js | nextjs.org/docs |
| Vitest | vitest.dev |
| Playwright | playwright.dev |
| Tailwind CSS | tailwindcss.com/docs |
| hairline | github.com/lucasmarkes/hairline (the README is the library's official documentation) |

A tool not listed: find its project-owned docs domain, add a row here in the same change, then use it.
Not allowed as evidence: blogs, Medium, Stack Overflow, vendor marketing pages, YouTube, other AI output,
the user's older notes in `content/` (those are a map of what to cover, never a source of facts).

## Procedure

1. List the claims the page needs before writing prose (one line each).
2. For each claim fetch the official page and write a source card in `content/sources/<tool>/<slug>.md`:
   ```
   claim: <one sentence in our words>
   url: <exact page URL, with anchor>
   version: <doc version shown on the page>
   fetched: <YYYY-MM-DD>
   quote: "<the supporting sentence(s), verbatim, under 40 words>"
   ```
3. Write the page from the cards only. Each paragraph, diagram label and simulator rule carries the card id.
4. A claim the docs do not support is removed, or kept as "the docs do not say" with the page that was checked.
   Never fill the gap from memory.
5. Version-sensitive behaviour (defaults, config names, deprecated APIs) states the version on the page.
6. DAGs and code samples use only operators, classes and config keys that appear in the fetched docs for that version.

## Review check (fact-checker runs this)

- Every claim on the page maps to a card; every card URL is on an allowed domain; every quote is found on the fetched page.
- No card older than 180 days on a page being edited.
- Verdict format from `~/.claude/CLAUDE.md` (PASS or FAIL with file:line fixes).
