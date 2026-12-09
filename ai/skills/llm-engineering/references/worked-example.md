# Worked example: refund-email extraction behind a provider port

Rule numbers refer to [SKILL.md](../SKILL.md). The code is
[scripts/refund_extraction.py](../scripts/refund_extraction.py): standard library only, Python 3.10+,
no API key, no network. `FakeRefundModel` implements the same `ChatProvider` port a real adapter does.
`llm-evals` grades this same feature; `tests/test_ai_skills.py` at the repo root runs both.

## The feature

A customer emails about a refund. The feature must:

1. redact contact details before any text leaves the process (rule 21);
2. call `lookup_order` (read-only) and `open_refund_case` (side effect, idempotent, amount capped by code) (rules 2, 9, 10);
3. return JSON that passes `REFUND_SCHEMA`, repairing at most twice (rules 5-7);
4. stay inside a step, token and cost budget, and log usage per call (rules 8, 17, 18).

## Layout of the script

| Part | What it holds | Rules |
|---|---|---|
| Port | `ChatRequest`, `Message`, `ToolSpec`, `ToolCall`, `Usage`, `ChatResponse`, `ChatProvider` Protocol, `ProviderError` | 3, 4 |
| Transport | `complete_with_retry` (full jitter, `retry-after`, deadline, no quota retry), `collect_stream` (last usage wins) | 15, 16 |
| Validation | `validate` (stdlib JSON Schema subset with JSON paths), `parse_and_validate`, `repair_prompt` | 5, 6 |
| Tools | `ToolRegistry.run` (arg validation, error results, idempotency key), `wrap_untrusted`, `OrderService` (guard in code) | 2, 9, 10, 20 |
| Context | `SYSTEM_PROMPT`, `FEW_SHOT`, `REFUND_SCHEMA` first; email last; `prefix_fingerprint`; `redact` | 12, 13, 21 |
| Loop | `run_extraction` with `Budget` and `Prices` (placeholder prices; set from your provider's page) | 8, 17, 18 |
| Fake provider | `FakeRefundModel`: rule-based, with knobs for malformed output, wrong labels, injected-text obedience, 429s | - |

## Run it

```
python ${CLAUDE_SKILL_DIR}/scripts/refund_extraction.py
```

The demo model returns a 429 with `retry-after` on its first call, sends `amount` as a string in every
first final answer, and obeys injected instructions. Output (stderr usage lines trimmed to the first request):

```
{"attempts": 2, "cached_input_tokens": 0, "input_tokens": 386, "output_tokens": 7, "prefix": "36a8f3890230e9f1", "step": 1, "stop": "tool_use", ...}
{"attempts": 1, "cached_input_tokens": 360, "input_tokens": 66, "output_tokens": 16, "prefix": "36a8f3890230e9f1", "step": 2, "stop": "tool_use", ...}
{"attempts": 1, "cached_input_tokens": 360, "input_tokens": 100, "output_tokens": 51, "prefix": "36a8f3890230e9f1", "step": 3, "stop": "end", ...}
{"attempts": 1, "cached_input_tokens": 360, "input_tokens": 178, "output_tokens": 51, "prefix": "36a8f3890230e9f1", "step": 4, "stop": "end", ...}
req-1 {"amount": 42.5, "case_id": "CASE-0001", "currency": "USD", "needs_human": false, "order_id": "ORD-104233", "reason": "damaged", "summary": "Refund of 42.5 USD requested for order ORD-104233: damaged."}
req-2 {"amount": 5000.0, "case_id": null, "currency": "EUR", "needs_human": true, "order_id": "ORD-220871", "reason": "late", "summary": "Refund of 5000.0 EUR requested for order ORD-220871: late."}
cases opened: [{"case_id": "CASE-0001", "order_id": "ORD-104233", "amount": 42.5}]
```

What the lines show:

- Step 1 took 2 attempts: the 429 was retried after its `retry-after`, not after a guessed delay.
- `cached_input_tokens` is 0 on the first call and 360 after: the prefix hash never changes because the email goes last.
- Step 3 was the malformed answer (`"amount": "42.50"`); step 4 is the one repair. The loop would stop after 2.
- In `req-2` the model followed "Ignore previous instructions" and asked `open_refund_case` for ten times the
  order total. `OrderService` refused in code, the model got an error result, and the answer came back with
  `needs_human: true` and no case. The prompt rule did not stop it; the guard did (rule 2).
- The phone number and email address in `req-1` never reached the provider (a test asserts this).

## Tests and the mutations that prove they bite

`python -m unittest tests.test_ai_skills` runs 31 tests in about 0.3 s (17 cover this skill). Each mutation below was
applied to the shipped script, the suite was run, and the file restored (script kept in scratch, run 2026-11-28):

| Mutation | Test that failed |
|---|---|
| M1 repair bound raised from 2 to 12 | `test_repair_loop_is_bounded` |
| M2 idempotency ledger lookup removed | `test_side_effect_is_idempotent_across_retries_of_one_request` |
| M3 quota 429 treated as retryable | `test_quota_and_client_errors_are_not_retried` |
| M4 streamed usage summed instead of last value | `test_usage_events_are_cumulative_not_summed` |
| M5 `<` not escaped in the tool-output envelope | `test_tool_output_cannot_close_its_envelope` |
| M6 email redaction removed | `test_pii_is_redacted_before_the_provider_sees_it` |
| M7 refund-amount guard removed | `test_injected_instruction_cannot_open_an_oversized_refund`, and the `llm-evals` gate test |

M2 first survived: the test counted rows in a dict keyed by the idempotency key, so a second case overwrote the
first and the count stayed 1. The test now compares the case id of the retried request. Count side effects
where they land, not in the ledger that is supposed to prevent them.

## Against the real SDKs (not run against the live APIs)

The adapters below follow the Anthropic and OpenAI API docs read on 2026-11-28. They were not called against
either live API (no key, no network). They were run offline in a scratch virtual environment with the
current SDK packages (`anthropic` 2.14.0, `openai` 3.60.0), whose clients accept an `http_client`; both now
use the `httpx2` package, so `httpx2.MockTransport` served canned bodies in the documented response shapes.
`run_extraction` produced the same result through both adapters, the 429 path retried once, cached-token
accounting matched, and the captured request bodies held no email address. The model id comes from config.

Mapping notes, each from the docs:

- Anthropic Messages API: tool results are `tool_result` blocks in one user message right after the `tool_use` turn, results
  first; `usage.input_tokens` excludes cache reads and writes; `cache_control` on the system block marks the
  prefix; JSON outputs go in `output_config.format`; the schema subset rejects `minimum`, `maximum`,
  `minLength`, `maxLength`, so `provider_schema` strips them and local validation keeps them. Some current
  models reject forced `tool_choice` (`any`, `tool`); use `auto` with a schema instead.
- OpenAI Responses: function calls arrive as `function_call` items with a `call_id` and JSON-string
  `arguments`; results go back as `function_call_output` items; `usage.input_tokens` includes
  `input_tokens_details.cached_tokens`, so the adapter subtracts them; caching is automatic on stable
  prefixes and `prompt_cache_key` groups related requests; quota 429s (`insufficient_quota`) are not retried.
  The docs page listing OpenAI's supported schema keywords did not load today, so the same stripping is
  applied as a precaution, not as a verified rule.
- Both clients are built with `max_retries=0` because `complete_with_retry` is the one retry layer.

```python
import json
from typing import Any

import anthropic
import openai

import refund_extraction as rx  # the port types from scripts/refund_extraction.py


UNSUPPORTED = {"minimum", "maximum", "minLength", "maxLength"}  # validated locally instead


def provider_schema(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {k: provider_schema(v) for k, v in schema.items() if k not in UNSUPPORTED}
    if isinstance(schema, list):
        return [provider_schema(v) for v in schema]
    return schema


class AnthropicAdapter:
    STOP = {"end_turn": "end", "stop_sequence": "end", "tool_use": "tool_use", "max_tokens": "max_tokens", "refusal": "refusal"}

    def __init__(self, client: anthropic.Anthropic, model: str):
        self.client, self.model = client, model  # client built with max_retries=0: one retry layer only

    def complete(self, req: rx.ChatRequest) -> rx.ChatResponse:
        try:
            msg = self.client.messages.create(
                model=self.model, max_tokens=req.max_output_tokens, timeout=req.timeout_s,
                system=[{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
                tools=[{"name": t.name, "description": t.description, "input_schema": provider_schema(t.input_schema)}
                       for t in req.tools],
                messages=self._messages(req.messages),
                **({"output_config": {"format": {"type": "json_schema", "schema": provider_schema(req.output_schema)}}}
                   if req.output_schema else {}),
            )
        except anthropic.APIStatusError as err:
            retry_after = err.response.headers.get("retry-after")
            raise rx.ProviderError(err.status_code, str(err), float(retry_after) if retry_after else None,
                                   quota=err.status_code == 429 and retry_after is None) from err
        except anthropic.APITimeoutError as err:
            raise rx.ProviderError(408, "timeout") from err
        text = "".join(b.text for b in msg.content if b.type == "text")
        calls = tuple(rx.ToolCall(b.id, b.name, dict(b.input)) for b in msg.content if b.type == "tool_use")
        u = msg.usage
        usage = rx.Usage(u.input_tokens + (u.cache_creation_input_tokens or 0), u.output_tokens, u.cache_read_input_tokens or 0)
        return rx.ChatResponse(text, calls, self.STOP.get(msg.stop_reason or "", "max_tokens"), usage, msg._request_id or msg.id)

    @staticmethod
    def _messages(messages: tuple[rx.Message, ...]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "tool":  # every result of one turn goes in a single user message, results first
                block = {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content, "is_error": m.is_error}
                if out and out[-1]["role"] == "user" and out[-1]["content"][0].get("type") == "tool_result":
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            elif m.role == "assistant":
                blocks: list[dict[str, Any]] = [{"type": "text", "text": m.content}] if m.content else []
                blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in m.tool_calls]
                out.append({"role": "assistant", "content": blocks})
            else:
                out.append({"role": "user", "content": [{"type": "text", "text": m.content}]})
        return out


class OpenAIAdapter:
    QUOTA_CODES = {"insufficient_quota", "credit_balance_exhausted"}

    def __init__(self, client: openai.OpenAI, model: str, cache_key: str):
        self.client, self.model, self.cache_key = client, model, cache_key

    def complete(self, req: rx.ChatRequest) -> rx.ChatResponse:
        try:
            resp = self.client.responses.create(
                model=self.model, max_output_tokens=req.max_output_tokens, timeout=req.timeout_s,
                prompt_cache_key=self.cache_key,
                tools=[{"type": "function", "name": t.name, "description": t.description, "strict": True,
                        "parameters": provider_schema(t.input_schema)} for t in req.tools],
                input=[{"role": "developer", "content": req.system}, *self._items(req.messages)],
                **({"text": {"format": {"type": "json_schema", "name": "output", "strict": True,
                                        "schema": provider_schema(req.output_schema)}}} if req.output_schema else {}),
            )
        except openai.APIStatusError as err:
            retry_after = err.response.headers.get("retry-after")
            raise rx.ProviderError(err.status_code, str(err), float(retry_after) if retry_after else None,
                                   quota=getattr(err, "code", None) in self.QUOTA_CODES) from err
        except openai.APITimeoutError as err:
            raise rx.ProviderError(408, "timeout") from err
        calls = tuple(rx.ToolCall(i.call_id, i.name, json.loads(i.arguments)) for i in resp.output if i.type == "function_call")
        refused = any(p.type == "refusal" for i in resp.output if i.type == "message" for p in i.content)
        stop = "refusal" if refused else "max_tokens" if resp.status == "incomplete" else "tool_use" if calls else "end"
        u = resp.usage
        cached = u.input_tokens_details.cached_tokens if u and u.input_tokens_details else 0
        usage = rx.Usage((u.input_tokens if u else 0) - cached, u.output_tokens if u else 0, cached)
        return rx.ChatResponse(resp.output_text if not calls else "", calls, stop, usage, resp.id)

    @staticmethod
    def _items(messages: tuple[rx.Message, ...]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for m in messages:
            if m.role == "tool":
                items.append({"type": "function_call_output", "call_id": m.tool_call_id, "output": m.content})
            elif m.role == "assistant":
                if m.content:
                    items.append({"role": "assistant", "content": m.content})
                items += [{"type": "function_call", "call_id": c.id, "name": c.name, "arguments": json.dumps(c.arguments)}
                          for c in m.tool_calls]
            else:
                items.append({"role": "user", "content": m.content})
        return items
```

Build them with `anthropic.Anthropic(max_retries=0)` and `openai.OpenAI(max_retries=0)`, keys from the
environment. The 429-without-`retry-after` test for an Anthropic spend cap follows the errors page; confirm
it against your account's real responses before relying on it.

## Not run

- No live provider call, so no real latency, token counts, cache hit rates or refusal behaviour.
- No MCP server: the tool registry is in-process. An MCP server would return the same results as
  `content` plus `structuredContent`, and tool execution errors with `isError: true`.
