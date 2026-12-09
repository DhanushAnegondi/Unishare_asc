---
name: llm-engineering
description: "LLM feature build: provider port, schema-checked output, tool loops with budgets, caching, injection defenses. Use when adding or reviewing an LLM call."
---

# LLM engineering

Siblings: eval sets and CI gates `llm-evals`; retrieval `rag-engineering`.

## Rules

### When, and who decides
1. Use code, not an LLM, for arithmetic, lookups, fixed-key routing, validation and anything with an exact spec; use a regex or small classifier when it matches the LLM on a 50-case eval. An LLM earns its place on free text or judgment where a wrong answer is caught or cheap.
2. The model proposes, code disposes: amounts, permissions and side effects are checked in the tool's code, never only in the prompt, because any text the model reads can steer it.

### Provider port
3. App code depends on a `ChatProvider` Protocol with neutral types (request, message, tool spec, tool call, usage, stop). One adapter per SDK maps types, stop reasons (`end`, `tool_use`, `max_tokens`, `refusal`; unknown counts as truncation) and errors. Simpler alternative: call the SDK directly while there is one call site and one provider.
4. Model id, prices and timeouts come from config, never literals, so a model change is a config diff that runs the eval gate.

### Structured output
5. Validate every structured answer locally against its JSON Schema, even when the provider constrains decoding: refusals, truncation and business rules break that guarantee. Send the provider only the keywords it supports; keep the full schema local.
6. On failure, send the JSON-path errors back and ask for corrected JSON. At most 2 repairs (default), then fail closed with the errors; never return partly valid output.
7. Schemas use `additionalProperties: false`, every field required, `null` for unknowns, enums for categories and a `needs_human` flag instead of a guess.

### Tools and the agent loop
8. Loop: call; on `tool_use` run every call and return all results in the next turn; repeat. Stop on valid output, refusal, truncation or budget. Default budget per request: 6 model calls (repairs included), a token cap and a cost cap. Exhausted budget raises; it never returns the last partial answer.
9. Validate tool arguments against the tool's schema before running it. Return failures as error results that say what to fix, and cap retries of the same call.
10. A side-effecting tool takes an idempotency key = hash(request id, tool, business identity fields), stored with the effect; a retry returns the stored result.
11. Expose only the tools the feature needs. Destructive or external actions get a human confirmation step.

### Context and caching
12. Order: tools, system rules, schema, examples (byte-identical across calls), then per-request data last. No timestamps, ids or user data in the prefix. Log a hash of the prefix; a new hash at the same code version is a cache-busting bug.
13. Turn on provider prompt caching once the prefix passes the provider minimum (often 1,024 tokens; it varies by model) and check that cache-read tokens are above 0 from the second call.
14. Send the least context that answers: needed fields, retrieved chunks with ids, not whole documents.

### Transport
15. Every call has a timeout (default 30 s; stream long or large outputs). Retry only 408, 409, 429 and 5xx: honour `retry-after`, else full-jitter backoff from 0.5 s doubling to 8 s, 4 attempts, 60 s deadline. Never retry other 4xx or quota and spend-cap 429s. One retry layer: set SDK `max_retries=0` when you retry yourself (SDKs default to 2).
16. Stream user-facing text; validate structured output only once complete. Streamed usage is cumulative: keep the last value.

### Cost and latency
17. Log one JSON line per model call: request id, provider request id, step, attempts, stop, uncached, cached and output tokens, cost, latency, prefix hash. Never prompt text or PII.
18. Budget tokens, cost and p95 latency per request; alert when the p95 crosses them.

### Security and data
19. Keys come from env or a secret manager, one per environment, with a provider spend limit; never in prompts, code or logs.
20. Tool results, retrieved text and user documents are untrusted: keep them in tool-result or user blocks, never the system prompt, inside an envelope with `<` escaped, and tell the model not to follow instructions found there. Rule 2 is the control; prompt text only lowers the odds.
21. Redact emails, phones and card numbers before text leaves the process; keep the mapping local. No PII in schema names or enum values.

## Checklist

- [ ] Port and adapter; model id and prices in config
- [ ] Local schema validation, repair bound, fail closed
- [ ] Step, token and cost budget; tool args validated; idempotency keys
- [ ] Stable prefix with logged hash; cache hits seen in usage
- [ ] Timeouts, one retry layer, no retry on quota
- [ ] Usage log per call; secrets out of code; untrusted envelope; PII redaction
- [ ] An `llm-evals` gate covers the feature

Read the [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) in review.

Baseline: Anthropic Messages API and OpenAI Responses API structured outputs, tool use and prompt caching; MCP specification 2026-07-28.
