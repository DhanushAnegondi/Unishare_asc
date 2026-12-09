# Module contract: {{operation}}
Adapt to the existing language and modules. Add an interface only when the seam has a real consumer/test need.

Owned files and callers: {{paths}}
Public operation: {{signature or API}}
Input validation and invariants: {{types and rules}}
Output meaning: {{computed / committed / accepted}}
Dependencies passed explicitly: {{clock/client/store}}

| Outcome | Observable result | Side effects allowed | Caller action |
|---|---|---|---|
| Valid input | {{result}} | {{writes}} | {{action}} |
| Invalid input | {{error}} | {{none or stated}} | {{action}} |
| Transport/commit uncertainty | {{error}} | {{possible state}} | {{reconcile/retry}} |

Resource and transaction owner: {{module}}
Concurrency/cancellation semantics: {{needed rules or not applicable}}
Public-contract fixtures and exact checks: {{commands}}
Evidence and remaining gaps: unverified
