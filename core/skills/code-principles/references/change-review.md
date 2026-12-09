# Reviewing a complete code change

This worksheet is a local review aid; project acceptance and review gates remain authoritative.

Trace an external input through validation, computation, persistence and returned result. Identify where trust changes and where failure can leave a partial side effect. A successful return must describe committed work, rather than scheduled or attempted work.

For SQL, bind values and separately constrain dynamic identifiers. A value placeholder does not make an arbitrary table name safe. Inspect logs and exception messages for credentials and sensitive payloads.

Test visible behavior at the public seam. An internal call-count assertion can survive an incorrect result; pair collaborator tests with independently expected output. Inject a fixed clock where time changes the result. A mock's interface specification helps detect invalid member access but does not establish real database behavior.

Pitfalls: catching an exception and continuing after a failed write; retrying a request whose outcome is unknown; changing a shared helper without checking callers. Review connected code and choose a failure fixture that would expose each applicable case.

Slop pass: for each added line, name the reviewer question it answers; for each new abstraction, parameter or check, name the caller or the state that needs it. Unanswered items are removed before review, not defended in it.

Adaptation: record affected callers, permitted side effects, sensitivity and expected workload before filling the template. Size-related rules in the skill are local conventions, not source mandates.
