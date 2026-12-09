# Architecture alternatives and evidence

Use for a new pipeline, changed boundary or consequential platform choice.

Begin with users, external systems and the data crossing the system boundary. Then show deployable services and their responsibilities. C4 distinguishes context, container and deeper diagrams; a C4 container means a running/deployable unit, not necessarily a Docker container. Select views that answer the decision rather than drawing every level.

Compare the simplest feasible design against alternatives using the project's latency, throughput, recovery, security and operating constraints. Record why an extra broker, scheduler or serving store earns its resource and operational cost. Separate measured capacity from estimates and provider claims.

Name the atomic publication boundary and each independent failure domain. A table format's atomic commit is narrower than an end-to-end guarantee; connector behavior and replay retention require separate evidence.

Pitfalls: documenting only the happy path; proposing a stack that cannot fit the host; treating a diagram as proof of implementation. Show a recovery path and call the topology planned until observed.

Adaptation: fill audience, constraints, deployment environment, data classification and decision horizon. Use the project's required diagram renderer and ADR location.

## Sources
- C4 diagram levels
- Iceberg reliability
