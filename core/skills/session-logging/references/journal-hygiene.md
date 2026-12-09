# Journal hygiene and continuity

OWASP logging guidance informs sensitive-data exclusion, event context and log integrity. Local file paths, event types and CLI remain harness conventions.

## Write useful events

Use the [tiers](../../delivery-loop/references/tiers.md) for proportional logging. Low work can use one outcome event with tier/reason and check; Standard/High preserve the additional plan, decision and gate records their scope needs. No separate narrative is needed merely because a routine correction occurred.

Record what happened, the affected task and the result; use a reference to detailed evidence instead of copying raw data. Distinguish a plan from an executed command and a worker's claim from an independent gate verdict. Record failures before retrying so the next session can understand the correction.

Do not include credentials, tokens, source payloads or row-level PII. A redaction helper is only a backstop; inspect the proposed message. Avoid untrusted multiline data in command arguments. Use the documented structured logger rather than editing the append-only event stream manually.

## Adapt to the project

Choose the project task prefix, journal path and actual agent identity. The core hooks (`plugins/core/hooks/`) write no events: they shape the compaction summary, resume from `STATE.md` and block stale stops. Log events manually and state which automation did not run. A useful handoff preserves active scope, decisions, unresolved failures, exact evidence locations and the next smallest step; it is not a duplicate of every event. Follow actual retention/access rules rather than assuming developer logs are public.
