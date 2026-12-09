# Change review: {{change}}
Copy into the project's review artifact; replace placeholders and delete inapplicable rows with reasons. Blank evidence is unverified.

Public behavior: {{before → after}}
Input trust boundary: {{entry and validation}}
Commit boundary: {{durable operation}}
Callers inspected: {{paths and relevant assumptions}}

| Concrete failure case | Expected observable result | Test/inspection command | Actual evidence |
|---|---|---|---|
| Invalid boundary input | {{rejection without partial write}} | {{command}} | unrun |
| Write succeeds, response lost | {{retry/reconcile behavior}} | {{command}} | unrun |
| Sensitive value in error | {{redacted diagnostic}} | {{command}} | unrun |
| Added abstraction, parameter or check | {{the caller or state that needs it, or removed}} | diff read | unrun |

Findings: {{severity, path, case, smallest fix}}
Unverified behavior and next owner: {{details}}
