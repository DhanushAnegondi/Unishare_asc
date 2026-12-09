# Module contracts before abstractions

This is a local design aid for an implementation slice, not a requirement to introduce interface classes.

Describe the smallest public operation and its input/output contract. Keep pure business rules separately testable where that reduces fixtures, while placing transaction ownership and resource lifetime in explicit adapters. An interface is useful when it gives a real testing or replacement seam; do not add repositories, factories or managers solely to match a diagram.

For a Python seam, a Protocol can describe required behavior for static checking. It does not validate external payloads at runtime. Keep runtime validation at the input boundary, and choose error results/exceptions that let callers distinguish invalid input, retryable transport failure and uncertain commit outcome.

A context manager must release resources on both success and exceptions. Define whether it commits, rolls back or only closes; closure and persistence are distinct responsibilities.

Pitfalls: importing an adapter starts network activity; callers cannot tell whether a failed call wrote data; tests mock the implementation's internal call order. Check callers and test the public contract, plus a real adapter integration where persistence matters.

Adaptation: use the project's language, existing abstractions and ownership conventions. Document concurrency and cancellation only for operations that can run concurrently.

## Sources
- Python 3.12 typing and Protocol
- Python 3.12 context managers
