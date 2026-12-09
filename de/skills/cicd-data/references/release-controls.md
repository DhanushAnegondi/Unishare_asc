# Release controls and workflow pitfalls

The matrix and evidence requirements below are local guidance applied alongside the project's own gates; they follow GitHub Actions workflow semantics and the release-engineering practice of building once and promoting the same artifact.

## Design the actual enforcement

Trace event → path/branch filters → job dependencies/conditions → command exit → required status. Test that a relevant change triggers the intended checks; inspect skipped jobs rather than inferring enforcement from a green workflow page. Scope token permissions to the jobs that need them, and treat contributed code as untrusted input.

Bind tested source, built artifact and deployed artifact to the same revision. Record workflow run and artifact identifiers. Rehearse migration order and rollback on representative local/dev state; code rollback alone may not restore changed data. Serialize conflicting promotions for a shared environment using the platform's supported concurrency controls.

## Project adaptation

Choose runner architecture, supported trigger events, check names, credential boundary and release environment to match the repository. Validate syntax locally with the platform's linter (`actionlint` for GitHub Actions, `glab ci lint` for GitLab CI) before the first run. A release matrix is a planning artifact until each command and remote run has actual evidence. Do not copy a generic production promotion policy over the user's approval rules.
