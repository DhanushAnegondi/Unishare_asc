---
name: rag-engineering
description: "Retrieval-augmented generation: chunking, hybrid search, reranking, citations, ACLs. Use when an LLM answers from your docs."
---

# RAG engineering

Siblings: the generation call, injection and PII rules `llm-engineering`; faithfulness and citation grading
`llm-evals`; warehouse-side pipelines `pipeline-design-patterns` (if installed).

## Rules

### RAG or long context
1. Try long context first when the corpus fits with room to spare (Anthropic's guidance: under about 200,000 tokens), changes rarely and every user may read all of it: put it in a cached prefix and run the same eval. Use RAG when the corpus is larger, changes often, or access differs by user.

### Chunking and metadata
2. Chunk by document structure: headings and sections, list items, table rows, code blocks. Split a long section on paragraph boundaries (default cap 120 words in the example, 200 to 400 tokens in production); never cut mid-sentence. Fixed windows with overlap only for text with no structure.
3. Each chunk carries a stable id (doc id + heading slug), doc id, title, heading path, source URL, `updated_at`, content hash and ACL groups. Index the title and heading path with the text so a section is findable by its context.

### Retrieval
4. Hybrid by default: BM25 catches identifiers, codes and rare terms; vectors catch paraphrase. Fuse ranks with reciprocal rank fusion (k = 60) instead of adding raw scores, whose scales differ.
5. Retrieve 20 to 150 candidates, rerank with a cross-encoder or provider reranker to the top 5 to 20, and pass only those. Measure that the reranker helps (rule 8); it costs latency.
6. Filter by the caller's ACL inside the query, before ranking and before any text reaches the model. Sync ACLs from the source system; never rely on the prompt to hide text, and test with a user who lacks access.
7. When no chunk clears a relevance floor, answer "not found" instead of generating.

### Measurement
8. Measure retrieval apart from generation on a labelled query set (50 to 200 queries in production; 16 in the example): recall@k at the k you pass to the model, and MRR. Label relevance as (doc id, answer span) so labels survive re-chunking. Baseline before changing chunking, embeddings, k or the reranker.
9. Grade generation separately with `llm-evals`: faithfulness to the cited chunks and citation validity. A generation fix cannot repair a retrieval miss.
10. Keep a held-out query split. Rerankers, prompts and thresholds tuned on the same queries they are scored on overstate quality.

### Citations
11. Give sources with ids (`[S1]`), chunk id and date; require a citation per claim; check in code that every cited id was provided. Prefer provider-native citations where they exist (search-result content blocks, file-search annotations).

### Freshness
12. Re-index incrementally from change events or a schedule: re-chunk changed docs by content hash, delete chunks of removed docs, leave unchanged chunks alone. Track index lag (`source updated_at` to `indexed_at`) as an SLO, default under 1 hour for policy docs.
13. Changing the embedding model or chunker means a full rebuild into a new index, a retrieval eval, then an alias swap; vectors from different models are not comparable.

### Safety
14. Retrieved text is untrusted input: apply the envelope and code-guard rules of `llm-engineering`. Strip or escape markup that could close the envelope.

## Defaults

| Need | Default | Deviate when |
|---|---|---|
| Fusion | RRF, k = 60 | one retriever clearly dominates on the eval: use it alone |
| Candidates, final k | 50, then 5 to 20 after rerank | long answers need more context: raise k and re-measure recall@k |
| ACL | pre-filter in the index query | source system enforces per-document auth at read: also re-check there |
| Re-index | incremental by content hash | embedding model or chunker change: full rebuild |

## Checklist

- [ ] Long context tried and compared, or RAG justified
- [ ] Structural chunks with stable ids, metadata and content hashes
- [ ] Hybrid retrieval, RRF, rerank measured
- [ ] ACL filter before ranking; test user without access
- [ ] Labelled queries; recall@k and MRR baselined; held-out split
- [ ] Citations checked in code; "not found" path
- [ ] Incremental re-index, deletes, index-lag SLO

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) in review.

Baseline: hybrid BM25 plus embeddings with reciprocal rank fusion, reranking, contextual retrieval, recall@k.
