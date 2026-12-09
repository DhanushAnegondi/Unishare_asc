# Worked example: retrieval over a small handbook

Rule numbers refer to [SKILL.md](../SKILL.md). The code is [scripts/rag_retrieval.py](../scripts/rag_retrieval.py)
(standard library only, Python 3.10+). The corpus is [assets/corpus.json](../assets/corpus.json): 9 markdown
docs, 24 sections, three of them restricted (`eng`, `hr`, `support`). The labelled queries are
[assets/queries.json](../assets/queries.json): 16 queries, each with the user's groups, the answer doc and an
answer span.

## What is real and what stands in

| Part | In the example | In production |
|---|---|---|
| Lexical | Okapi BM25, k1 = 1.2, b = 0.75, own tokenizer | search engine BM25 with an analyzer (stemming, synonyms) |
| Vector | `hashed_vector`: word and character-trigram feature hashing, 512 dims | an embedding model; same `cosine` and same fusion |
| Fusion | reciprocal rank fusion, k = 60 | the same |
| Rerank | `rerank`: query-term coverage, ties by fused rank | a cross-encoder or provider reranker over the top 20 to 150 |
| ACL | `groups` filter before ranking | the same filter inside the index query, synced from the source |

The hashed vectors share spelling, not meaning: they match "roll back" to "rollback" through trigrams but
would never match "refund" to "money back". Treat every vector number below as a property of this stand-in.

## Run it

```
python ${CLAUDE_SKILL_DIR}/scripts/rag_retrieval.py --k 3
```

Measured 2026-11-28, all 16 queries, groups from each query:

| Chunker | Mode | recall@1 | recall@3 | recall@5 | MRR (k = 5) |
|---|---|---|---|---|---|
| headings | bm25 | 0.688 | 1.0 | 1.0 | 0.833 |
| headings | vector | 0.875 | 0.938 | 1.0 | 0.922 |
| headings | hybrid | 0.812 | 1.0 | 1.0 | 0.906 |
| headings | hybrid+rerank | 0.938 | 1.0 | 1.0 | 0.969 |
| fixed 25 words | bm25 | 0.562 | 0.688 | 0.75 | 0.627 |
| fixed 25 words | hybrid+rerank | 0.625 | 0.75 | 0.75 | 0.667 |

What it shows:

- Structure matters most. Fixed 25-word windows cut answer spans in half (`q01`, `q05`, `q07`, `q09` miss at
  every k) and lose the heading context. Part of that drop comes from the labelling rule: a split span is a
  miss by definition, which is also what the model would see.
- recall@5 is 1.0 for every heading-based mode: with 24 chunks, k = 5 is a fifth of the corpus. Report recall
  at the k you actually pass to the model, and at k = 1 to see ranking quality (rule 8).
- Hybrid did not beat the best single retriever at k = 1 (0.812 vs 0.875 for vector). RRF averages ranks; it
  protects against either retriever's blind spot, it does not guarantee the top slot.
- For "what counts as a sev1", BM25 ranks `oncall#escalation` above `incident-severity#sev1` (both contain
  `sev1`), and the hashed vector misses `sev1` in its top 3 because `sev1`, `sev2` and `sev3` share trigrams.
  The reranker fixes neither; this one query is why recall@1 is not 1.0.
- For "E-4012", BM25 and vector both find the error-code section first: the tokenizer keeps `e-4012` whole.

## Access control at retrieval time

`search` filters by `groups` before scoring. An `eng` user asking "salary band for senior engineers" gets
`oncall#paging-policy`, `deploy-process#release-train`, `incident-severity#sev3`: nothing from `salary-bands`,
in every mode. An `hr` user gets `salary-bands#bands` first. The `eng` result also shows rule 7: the example
has no relevance floor, so it returns three unrelated chunks where it should say "not found".

## Re-indexing

`Index.upsert` compares chunk ids and content hashes. Changing "kept for 30 days in hot storage" to 14 days and
deleting `vpn-access` gives `{"added": 0, "updated": 1, "unchanged": 21, "removed": 2}`, and the logs query
returns the 14-day text. The example rebuilds its small in-memory structures after a change; a production
index updates or deletes the changed rows only.

## Citations

`build_context` numbers sources with chunk ids and dates:

```
<source id="S1" chunk="data-retention#logs" updated="2026-07-20">
Application logs are kept for 30 days in hot storage and then removed. Audit logs are kept for one year.
</source>
```

`check_citations` rejects an answer with no `[S..]` marker and any marker that was not provided.

## Tests and mutations

`tests/test_ai_skills.py` holds 6 retrieval tests (recall@3 >= 0.9 and MRR >= 0.9 with heading chunks;
headings beat fixed windows; rerank raises MRR@1; ACL in every mode; incremental re-index; citations).
Mutations applied, suite run, file restored (2026-11-28):

| Mutation | Test that failed |
|---|---|
| M11 ACL filter removed | `test_access_control_is_applied_before_ranking` |
| M12 chunks of deleted docs kept | `test_reindex_touches_only_changed_sections_and_drops_deleted_docs` |
| M13 fixed-size chunking by default | recall, headings-vs-fixed and re-index tests |
| M14 rerank skipped | `test_rerank_improves_the_top_result` |

Caveat on rule 10: the reranker, the corpus and the queries were written by one author in one sitting, so
these numbers are not a held-out measurement.

## Against hosted retrieval (not run)

Not run: no API key in this environment. Both shapes follow the docs read on 2026-11-28; parameter names were
checked offline against the installed SDK packages (`anthropic` 2.14.0, `openai` 3.60.0).

Citable chunks on the Anthropic Messages API: pass retrieved chunks as `search_result` blocks in the user turn (or inside a
`tool_result`); citations come back as `search_result_location` with the `source` and block indexes. One text
block per sentence gives finer citations, since whole blocks are cited.

```python
content = [
    {"type": "search_result", "source": hit.chunk.chunk_id, "title": f"{hit.chunk.title} > {hit.chunk.heading}",
     "content": [{"type": "text", "text": hit.chunk.text}], "citations": {"enabled": True}}
    for hit in index.search(question, user_groups, k=5)
] + [{"type": "text", "text": question}]
message = client.messages.create(model=config.model, max_tokens=1024, messages=[{"role": "user", "content": content}])
```

OpenAI vector store search with an attribute filter standing in for the ACL:

```python
results = client.vector_stores.search(
    vector_store_id=config.store_id,
    query=question,
    max_num_results=20,
    filters={"type": "in", "key": "group", "value": user_groups},
    ranking_options={"ranker": "auto", "score_threshold": 0.3},
)
```

The retrieval guide also documents `ranking_options.hybrid_search` weights for keyword versus embedding
matches; the installed SDK's typed `RankingOptions` lists only `ranker` and `score_threshold`, so that field
would go through `extra_body` until the SDK catches up. Filters on a hosted store are only as good as the
attributes you set on each file: enforce the ACL there and test it as above.
