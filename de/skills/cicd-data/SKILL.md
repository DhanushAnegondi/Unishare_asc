---
name: cicd-data
description: "Data project CI/CD in its own style: PR CI, DB jobs, migrations, immutable releases, rollback. Use for workflow, deploy or Terraform changes."
---

# CI/CD for data

Trigger and promotion pitfalls: [release controls](references/release-controls.md). Detection commands, style mapping and the DB integration job: [adapting to the project](references/adapting-to-the-project.md). Bind checks, revision, artifact and recovery evidence in the [release matrix](assets/templates/release-matrix.md).

Tests: `pipeline-testing`. Checks and contracts: `data-quality`. Migration design and DDL: `db-development`. Post-deploy incidents: `pipeline-operations`.

## Adapt to the project first

1. Detect before writing: workflow files (`.github/workflows/`, `.gitlab-ci.yml`, `Jenkinsfile`, `.circleci/`, `.buildkite/`), task runners (`Makefile`, `justfile`, `Taskfile.yml`), `tox.ini` or `noxfile.py`, `package.json` scripts, `.pre-commit-config.yaml`, Dockerfiles and compose files, existing job and check names, the branch protection's required checks.
2. Extend in that style: same CI platform, runner labels, task entry points (a job calls `make test` if the project does, not a new inline command), naming, caching and secrets pattern. A reviewer should not be able to tell which job is new from its shape.
3. Add a gate only where evidence is missing: map each claim the project must prove (lint, types, unit, DB integration, data diff, contract, migration) to an existing job; add a job or step only for the gaps. Never replace a project's CI wholesale; a migration between CI platforms is its own decision with an ADR.
4. Reuse caches the project already has; add uv caching (`astral-sh/setup-uv` with `enable-cache: true`, `uv sync --locked`) for Python only where the project uses uv, and the matching cache for its own tool otherwise.
5. DB integration jobs use pinned service images matching the deploy target (`postgres:17`, `mysql:8.4`) with health checks, never a stand-in engine for a Postgres or MySQL project.
6. Every new or changed gate is seen failing once on a deliberate break before it is called done (`verification-gate`), and the PR carries a Blast radius section (`blast-radius`): renaming a job removes a required check.

## Pipeline rules

7. Local hooks mirror CI: CI reruns the project's hook set (`pre-commit run --all-files` or its task equivalent); local hooks are a convenience, CI is the gate. Projects with no hooks get `ruff check`, `ruff format --check`, `sqlfluff lint` (dialect set explicitly), `pyright` or `mypy`, a secret scanner, and YAML and JSON checks.
8. PR CI order, fail fast, cheapest first: lint -> typecheck -> unit -> DB integration -> slim dbt build -> data diff -> contract check -> migration dry run. A later stage never runs if an earlier one fails.
9. Slim dbt build: `dbt build --select state:modified+ --defer --state <prod-manifest-dir>` into a per-PR schema (`ci_pr_<number>`) or a zero-copy clone, with the prod manifest from the last successful deploy; drop PR schemas on close and in a nightly sweep older than 3 days.
10. PR CI p90 stays under 10 minutes; past that, shard, cache, narrow `state:modified+` or move the check to nightly. Do not raise the limit.
11. Contract check: diff contract files against the base; breaking changes fail unless the major version is bumped.
12. Migration dry run: apply to a fresh database and to a copy at prod schema, run the down script, assert the schema both ways. Migrations are expand then contract.
13. Deploy only versioned, immutable artifacts (wheel or image tagged with the commit SHA, dbt project plus manifest). Never deploy from a branch checkout. Data publishes through write-audit-publish or blue-green; never `TRUNCATE` then reload a table consumers read.
14. The PR holds a rollback plan before deploy: exact command, previous artifact tag, data restore path with retention checked, who decides.
15. Environments dev -> staging -> prod; prod behind a protected environment with required reviewers, and a wait timer for schema-changing releases.
16. Infrastructure: `plan` on the PR, `apply` only on merge from the pipeline, remote locked state; destroying stateful resources needs a named approver.
17. Dependency bot (the project's, else Renovate) opens weekly grouped PRs; lockfile committed; security updates not batched. CODEOWNERS on `.github/`, `infra/`, `migrations/`, `contracts/`.

## GitHub Actions hardening

18. Pin third-party actions to a full commit SHA with the version in a trailing comment.
19. `permissions: {}` at workflow level; grant per job the minimum (`contents: read`; `id-token: write` only where a cloud role is assumed).
20. Cloud access by OIDC with a role scoped to repo and environment; no long-lived keys in secrets.
21. `pull_request`, not `pull_request_target`, for untrusted code; never interpolate `${{ github.event.* }}` into `run:`, pass it through `env:`.
22. `concurrency`: cancel in progress for PR CI, never for deploy or `apply`. `timeout-minutes` on every job. `shell: bash` on steps that pipe, so `pipefail` is on.
23. One final `ci-gate` job (`if: always()`, `needs:` every check) is the required status, so a skipped job cannot pass.

## Checklist

- [ ] Existing CI, task runner, hooks and required checks inventoried before any edit
- [ ] New jobs use the project's runner, entry points, naming and caches; nothing replaced wholesale
- [ ] Each gap mapped to one added gate; each added gate seen failing once
- [ ] DB integration on pinned `postgres:17` or `mysql:8.4` service images with health checks
- [ ] PR CI in fail-fast order; slim build with `--defer`; PR schemas cleaned up
- [ ] Actions pinned, permissions minimal, OIDC, concurrency, timeouts, `ci-gate`
- [ ] Immutable artifact, expand-first migrations, rollback plan in the PR
- [ ] PR CI p90 under 10 minutes

Read [worked example](references/worked-example.md) before first use; check [failure modes](references/failure-modes.md) before review.

Baseline: GitHub Actions with `actions/checkout` v7, `astral-sh/setup-uv` v10, dbt Core 1.x, uv 0.13, Postgres 17, MySQL 8.4 LTS.
