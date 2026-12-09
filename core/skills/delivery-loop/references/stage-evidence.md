# Stage evidence and loop-back

Google SRE release engineering informs repeatable build/release practices. This harness's six-stage gates and ledger are local policy, not a claim that Google prescribes them.

## Select evidence by assumption

Apply [tiers](tiers.md) first. Stages guide applicable activities, not compulsory artifacts for every tier. Standard work may use one agent; High review and explicit project exits remain required.

Design evidence establishes the required behavior and workable interfaces. Build evidence establishes implementation behavior. Test evidence exercises real boundaries and plausible failures. Verify reconciles the actual artifact with requirements and review findings. Deploy evidence identifies the promoted artifact and rehearsed recovery. Observe evidence measures the agreed watch window.

A command recorded for yesterday's revision does not establish today's behavior after connected files change. Keep failed attempts as history and append the next result. Route a failure to the earliest broken assumption: a wrong contract returns to Design even if an integration test discovered it.

## Project adaptation and pitfalls

Use the project's real environment, release boundaries and watch window. Name inapplicable activities with reasons; do not fabricate deployment evidence for documentation work. A passing attestation checker establishes record consistency, not review completeness. Preserve stricter local gates and keep missing independent review open.
