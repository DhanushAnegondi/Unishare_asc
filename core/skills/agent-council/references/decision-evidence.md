# Decision evidence

AWS ADR process describes context, decision, consequences and superseding accepted records. The panel rubric below is a local harness convention, not an AWS requirement.

## Apply to the current decision

- Separate hard constraints from weighted preferences: a choice that exceeds the memory budget cannot win by scoring well elsewhere.
- Agree the question, criteria and evidence window before panelists write. Compare options against the same workload and failure model.
- Keep measured, cited and inferred claims distinct. Record missing evidence and a bounded spike when uncertainty could change the result.
- Include the strongest rejected alternative and a reversal signal. Supersede a consequential decision rather than silently rewriting its rationale.

## Pitfalls and adaptation

Scores conceal uncertainty if unsupported estimates are treated as measurements. A unanimous panel is not independent evidence when every member reads the same proposed answer. Adapt panel roles and rubric weights to the actual project and available runtime; record missing independent reviewers. Use the decision template for both a council record and an ADR draft, but keep their approval state explicit.
