# Release matrix: <change>
Customize repository, runtime, environment and approval rules before use.
Source revision: <SHA>
Tested artifact identity: <digest/tag>
## Enforcement
| Trigger / filter | Required job | Command | Expected failure case | Actual run/result |
|---|---|---|---|---|
| <PR/event> | <status name> | <exact command> | <negative control> | <pending or URL> |
## Promotion and recovery
| Environment | Artifact | Migration order | Smoke check | Rollback/data recovery | Owner/approval |
|---|---|---|---|---|---|
| <target> | <immutable ID> | <steps> | <command> | <command + retention limit> | <who> |
Open gaps: <unrun checks, skipped jobs, unavailable environment>
