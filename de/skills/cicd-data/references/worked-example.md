# Worked example: CI/CD for a dbt and Python repo

Scope: GitHub Actions for `acme/analytics`, a repo with a Python package (`src/`, pytest) and a dbt Core 1.x project on Amazon Redshift (provisioned cluster), applying [SKILL.md](../SKILL.md). Rule numbers refer to it. Action major versions in comments are the baseline this skill assumes (`actions/checkout` v7, `astral-sh/setup-uv` v10, `aws-actions/configure-aws-credentials` v6, `actions/upload-artifact` v7, `actions/download-artifact` v8); replace each `<sha>` with the commit the tag points to, read from `git ls-remote` on the action's repository or from the SHA the project's dependency bot already pins, and let the bot keep both in step (rules 17, 18).

## Situation

Today the repo runs `dbt build` on every PR against a shared `dev` schema with a long-lived AWS key, and deploys with `dbt run` from a branch checkout. PR CI takes 31 minutes at p90. The goal: slim CI under 10 minutes, no stored cloud keys, an immutable release, and a reviewed prod deploy that waits longer when contracts change.

## What the repo already had (rules 1 to 3)

| Found | Kept | Changed or added, and why |
|---|---|---|
| `.github/workflows/ci.yml`: one job `test` on `ubuntu-24.04`, required by branch protection, running `dbt build` against shared `dev` | Platform, runner label, `pull_request` trigger on `main` | Split into staged jobs; `ci-gate` replaces `test` as the required check in the same PR, with branch protection updated and the rename listed in the Blast radius section |
| `.pre-commit-config.yaml` with ruff, sqlfluff (`dialect: redshift`), gitleaks | The hook set as is | CI now runs it (`pre-commit run --all-files`); before, only developers did |
| `uv.lock`, `pyproject.toml` with pyright configured | uv, pyright | `uv sync --locked` plus `setup-uv` cache, because installs were uncached and `--frozen` hid a stale lock |
| No Makefile, justfile or tox | Nothing to call | Steps call `uv run <tool>` directly, the way the README tells developers to |
| `deploy.yml` running `dbt run` from a checkout | Workflow name, so dashboards and links keep working | Builds an immutable `release-<sha>` artifact; staging and prod install from it |

Not added: a separate Postgres or MySQL service job, because the warehouse is Redshift and the Python package has no database code; slim dbt CI against Redshift is the integration gate here.

## Decisions

| Decision | Rule |
|---|---|
| Stages chained with `needs:` lint -> typecheck -> unit -> dbt; inside the dbt job, steps run build -> data diff -> contract check, so a failed step stops the rest | 8 |
| Lint is `pre-commit run --all-files`, the same hooks developers run | 2, 7 |
| Unit matrix on Python 3.12 and 3.13; `diff-cover` gates new lines at 80% | 8, `pipeline-testing` rule 17 |
| `dbt build --select state:modified+ --defer --state prod-state` into `ci_pr_<number>`; Redshift has no zero-copy clone, so a per-PR schema | 9 |
| Prod manifest downloaded from the newest successful `deploy.yml` run; missing manifest fails the job instead of building everything | 9 |
| Per-PR schemas dropped on close and by a nightly sweep of PRs closed or idle for 3 days | 9 |
| Migration dry run: not applicable, the repo has no `migrations/`; schema changes go through dbt model contracts | 12 |
| Release artifact `release-<sha>` holds the wheel, an exported hash-pinned lockfile and the dbt project; staging and prod install from it, never from a checkout | 13 |
| dbt `table` materializations on Redshift build `<name>__dbt_tmp` and rename in one transaction, so consumers never read a truncated table | 13 |
| Staging deploys automatically; prod uses `prod`, or `prod-schema` (adds a 15-minute wait timer) when contracts or model YAML changed | 15 |
| Workflow `permissions: {}`; `id-token: write` only on jobs that assume a role; `actions: read` only where the manifest is downloaded | 19 |
| AWS roles trusted by OIDC `sub` claim per environment; no AWS key in secrets; dbt uses `method: iam` | 20 |
| `github.event.*` values reach scripts only through `env:` | 21 |
| PR CI cancels superseded runs; deploy never cancels | 22 |
| Every job has `timeout-minutes`; installs use `uv sync --locked`, which fails when `uv.lock` is stale | 4, 22 |
| `ci-gate` is the only required status check; it fails unless every needed job reports `success`, so a skipped job cannot pass | 23, release controls |
| Rollback is a re-run of the last good deploy run's prod job, which reuses that run's artifact | 14 |

## `.github/workflows/pr-ci.yml`

```yaml
name: pr-ci
on:
  pull_request:
    branches: [main]
permissions: {}
concurrency:
  group: pr-ci-${{ github.event.pull_request.number }}
  cancel-in-progress: true

jobs:
  lint:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions: { contents: read }
    steps:
      - uses: actions/checkout@<sha> # v7.x
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - run: uv sync --locked
      - run: uv run pre-commit run --all-files --show-diff-on-failure

  typecheck:
    needs: lint
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions: { contents: read }
    steps:
      - uses: actions/checkout@<sha> # v7.x
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - run: uv sync --locked
      - run: uv run pyright

  unit:
    needs: typecheck
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions: { contents: read }
    strategy:
      fail-fast: true
      matrix:
        python: ["3.12", "3.13"]
    steps:
      - uses: actions/checkout@<sha> # v7.x
        with: { fetch-depth: 0 }  # diff-cover compares against origin/main
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true, python-version: "${{ matrix.python }}" }
      - run: uv sync --locked
      - shell: bash  # adds -o pipefail
        run: |
          uv run pytest -m "unit and not quarantine" --strict-markers \
            --cov --cov-branch --cov-report=xml
          uv run diff-cover coverage.xml --compare-branch=origin/main --fail-under=80

  dbt:
    needs: unit
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    environment: ci  # OIDC sub = repo:<org>/<repo>:environment:ci
    permissions: { contents: read, id-token: write, actions: read }
    env:
      DBT_PROFILES_DIR: ${{ github.workspace }}/ci
      REDSHIFT_HOST: ${{ vars.REDSHIFT_HOST }}
      REDSHIFT_CLUSTER_ID: ${{ vars.REDSHIFT_CLUSTER_ID }}
      REDSHIFT_USER: ${{ vars.REDSHIFT_USER }}
      DBT_SCHEMA: ci_pr_${{ github.event.pull_request.number }}
      GH_TOKEN: ${{ github.token }}
    steps:
      - uses: actions/checkout@<sha> # v7.x
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - uses: aws-actions/configure-aws-credentials@<sha> # v6.x
        with:
          role-to-assume: ${{ vars.DBT_CI_ROLE_ARN }}
          aws-region: us-west-2
      - run: uv sync --locked && uv run dbt deps
      - name: Fetch prod manifest from the last successful deploy
        shell: bash
        run: |
          run_id=$(gh run list --workflow deploy.yml --branch main --status success \
            --limit 1 --json databaseId --jq '.[0].databaseId')
          if [ -z "$run_id" ]; then echo "::error::no successful deploy run; cannot defer"; exit 1; fi
          gh run download "$run_id" --name dbt-prod-manifest --dir prod-state
      - name: Slim build of modified models and children
        run: uv run dbt build --target ci --select state:modified+ --defer --state prod-state
      - name: Data diff against prod, last 7 days
        run: uv run python scripts/data_diff.py --state prod-state --dev-schema "$DBT_SCHEMA" --window-days 7
      - name: Contract breaking-change check
        shell: bash
        run: |
          git fetch --depth=1 origin main
          uv run python scripts/check_contracts.py --base origin/main contracts/
      - if: always()
        uses: actions/upload-artifact@<sha> # v7.x
        with:
          name: dbt-ci-${{ github.event.pull_request.number }}-${{ github.run_attempt }}
          path: target/run_results.json
          retention-days: 14

  ci-gate:  # the only required status check
    needs: [lint, typecheck, unit, dbt]
    if: always()
    runs-on: ubuntu-24.04
    timeout-minutes: 2
    permissions: {}
    steps:
      - shell: bash
        env:
          RESULTS: ${{ toJSON(needs.*.result) }}
        run: |
          echo "$RESULTS"
          echo "$RESULTS" | jq -e 'all(. == "success")'
```

`scripts/data_diff.py` runs the symmetric diff from `pipeline-testing` rule 12 over the last 7 days of each modified model. Redshift does not support `EXCEPT ALL`, so it uses the `GROUP BY` all columns with `COUNT(*)` form. `scripts/check_contracts.py` implements rule 11. Both are repo scripts, not shown.

## `.github/workflows/pr-cleanup.yml` and its macro

```yaml
name: pr-cleanup
on:
  pull_request:
    types: [closed]
  schedule:
    - cron: "17 9 * * *"  # 09:17 UTC nightly sweep
  workflow_dispatch:
permissions: {}
concurrency:
  group: pr-cleanup
  cancel-in-progress: false

jobs:
  drop-schemas:
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    environment: ci
    permissions: { contents: read, id-token: write, pull-requests: read }
    env:
      DBT_PROFILES_DIR: ${{ github.workspace }}/ci
      REDSHIFT_HOST: ${{ vars.REDSHIFT_HOST }}
      REDSHIFT_CLUSTER_ID: ${{ vars.REDSHIFT_CLUSTER_ID }}
      REDSHIFT_USER: ${{ vars.REDSHIFT_USER }}
      DBT_SCHEMA: ci_cleanup
      GH_TOKEN: ${{ github.token }}
      CLOSED_PR: ${{ github.event.pull_request.number }}
    steps:
      - uses: actions/checkout@<sha> # v7.x
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - uses: aws-actions/configure-aws-credentials@<sha> # v6.x
        with:
          role-to-assume: ${{ vars.DBT_CI_ROLE_ARN }}
          aws-region: us-west-2
      - run: uv sync --locked && uv run dbt deps
      - shell: bash
        run: |
          if [ -n "$CLOSED_PR" ]; then
            prs="$CLOSED_PR"
          else  # closed, or open with no activity for 3 days
            cutoff=$(date -u -d '3 days ago' +%FT%TZ)
            prs=$(gh pr list --state all --limit 200 --json number,state,updatedAt \
              --jq ".[] | select(.state != \"OPEN\" or .updatedAt < \"$cutoff\") | .number")
          fi
          list=$(echo $prs | tr ' ' ',')
          uv run dbt run-operation drop_pr_schemas --args "{pr_numbers: [$list]}"
```

```sql
{% macro drop_pr_schemas(pr_numbers) %}
  {% for n in pr_numbers %}
    {% set rel = api.Relation.create(database=target.database, schema='ci_pr_' ~ n) %}
    {% do adapter.drop_schema(rel) %}  {# drop schema if exists ... cascade #}
    {% do log('dropped ' ~ rel.schema, info=true) %}
  {% endfor %}
{% endmacro %}
```

## `.github/workflows/deploy.yml`

```yaml
name: deploy
on:
  push:
    branches: [main]
permissions: {}
concurrency:
  group: deploy-prod
  cancel-in-progress: false  # never kill a running deploy

jobs:
  build:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions: { contents: read }
    outputs:
      schema_change: ${{ steps.changes.outputs.schema_change }}
    steps:
      - uses: actions/checkout@<sha> # v7.x
        with: { fetch-depth: 0 }
      - id: changes
        shell: bash
        env: { BEFORE: "${{ github.event.before }}" }
        run: |
          if ! git cat-file -e "$BEFORE^{commit}" 2>/dev/null \
             || git diff --name-only "$BEFORE" HEAD | grep -qE '^(contracts/|models/.*\.yml$)'; then
            echo "schema_change=true" >> "$GITHUB_OUTPUT"   # unknown base counts as a schema change
          else
            echo "schema_change=false" >> "$GITHUB_OUTPUT"
          fi
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - run: uv build --wheel && uv export --locked --no-dev --no-emit-project -o requirements.lock
      - uses: actions/upload-artifact@<sha> # v7.x
        with:
          name: release-${{ github.sha }}
          path: |
            dist/
            requirements.lock
            .python-version
            dbt_project.yml
            packages.yml
            package-lock.yml
            models/
            macros/
            ci/profiles.yml
          retention-days: 90

  deploy-staging:
    needs: build
    runs-on: ubuntu-24.04
    timeout-minutes: 30
    environment: staging
    permissions: { contents: read, id-token: write }
    env:
      DBT_PROFILES_DIR: ${{ github.workspace }}/ci
      DBT_SCHEMA: analytics
      REDSHIFT_HOST: ${{ vars.REDSHIFT_HOST }}  # environment-level variables
      REDSHIFT_CLUSTER_ID: ${{ vars.REDSHIFT_CLUSTER_ID }}
      REDSHIFT_USER: ${{ vars.REDSHIFT_USER }}
    steps:
      - uses: actions/download-artifact@<sha> # v8.x
        with: { name: "release-${{ github.sha }}" }
      - uses: astral-sh/setup-uv@<sha> # v10.x
      - uses: aws-actions/configure-aws-credentials@<sha> # v6.x
        with:
          role-to-assume: ${{ vars.DBT_DEPLOY_ROLE_ARN }}
          aws-region: us-west-2
      - run: uv venv && uv pip sync requirements.lock && uv pip install --no-deps dist/*.whl
      - run: .venv/bin/dbt deps && .venv/bin/dbt build --target staging

  deploy-prod:
    needs: [build, deploy-staging]
    runs-on: ubuntu-24.04
    timeout-minutes: 45
    # prod: required reviewers; prod-schema: required reviewers plus a wait timer
    environment: ${{ needs.build.outputs.schema_change == 'true' && 'prod-schema' || 'prod' }}
    permissions: { contents: read, id-token: write }
    env:
      DBT_PROFILES_DIR: ${{ github.workspace }}/ci
      DBT_SCHEMA: analytics
      REDSHIFT_HOST: ${{ vars.REDSHIFT_HOST }}  # environment-level variables
      REDSHIFT_CLUSTER_ID: ${{ vars.REDSHIFT_CLUSTER_ID }}
      REDSHIFT_USER: ${{ vars.REDSHIFT_USER }}
    steps:
      - uses: actions/download-artifact@<sha> # v8.x
        with: { name: "release-${{ github.sha }}" }
      - uses: astral-sh/setup-uv@<sha> # v10.x
      - uses: aws-actions/configure-aws-credentials@<sha> # v6.x
        with:
          role-to-assume: ${{ vars.DBT_DEPLOY_ROLE_ARN }}
          aws-region: us-west-2
      - run: uv venv && uv pip sync requirements.lock && uv pip install --no-deps dist/*.whl
      - run: .venv/bin/dbt deps && .venv/bin/dbt build --target prod
      - uses: actions/upload-artifact@<sha> # v7.x
        with:
          name: dbt-prod-manifest  # pr-ci defers to this
          path: target/manifest.json
          retention-days: 90
```

## `ci/profiles.yml`

```yaml
analytics:
  target: ci
  outputs:
    ci: &redshift
      type: redshift
      method: iam  # temporary credentials from the OIDC-assumed role; no password
      host: "{{ env_var('REDSHIFT_HOST') }}"
      cluster_id: "{{ env_var('REDSHIFT_CLUSTER_ID') }}"
      user: "{{ env_var('REDSHIFT_USER') }}"
      region: us-west-2
      port: 5439
      dbname: analytics
      schema: "{{ env_var('DBT_SCHEMA') }}"
      threads: 8
    staging: *redshift
    prod: *redshift
```

The CI role needs `SELECT` on the prod `analytics` schema, because deferred `ref()`s to unmodified parents resolve there. It gets no write grant outside `ci_pr_*`.

## Environment protection and trust

Required reviewers and wait timers live in repository settings, not in YAML. Set them through the REST API so the configuration is reviewable (replace the team id):

```bash
gh api -X PUT repos/acme/analytics/environments/prod-schema --input - <<'JSON'
{"wait_timer": 15, "prevent_self_review": true, "reviewers": [{"type": "Team", "id": 1234567}], "deployment_branch_policy": {"protected_branches": true, "custom_branch_policies": false}}
JSON
```

`prod` uses the same body without `wait_timer`. `staging` and `ci` get `deployment_branch_policy` only. Trust policy of the deploy role:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::111122223333:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": [
            "repo:acme/analytics:environment:prod",
            "repo:acme/analytics:environment:prod-schema"
          ]
        }
      }
    }
  ]
}
```

The CI role trusts `repo:acme/analytics:environment:ci` only, so a PR job cannot assume the deploy role.

## Rollback section of the PR template

```markdown
## Rollback
- Command: `gh run rerun <run-id of the last good deploy> --job <deploy-prod job id>` (re-runs that SHA with its own artifact; possible for 30 days after the run)
- Previous artifact: `release-<previous sha>`
- Data restore: Redshift snapshot `<id>` restored with `restore-table-from-cluster-snapshot`; automated snapshot retention checked: <n> days
- Decides: <on-call data owner>
```

## Static check

GitHub-side behavior (OIDC exchange, environment approvals, artifact download) cannot be exercised locally. This script checks what can be checked offline: YAML parses, and rules 8, 18, 19, 21 and 22 hold.

```python
"""Static checks for the example workflows: YAML parses, and rules 18-22 of cicd-data hold."""
import pathlib, re, subprocess, sys
import yaml

root = pathlib.Path(sys.argv[1])
bad = []
for f in sorted(root.glob(".github/workflows/*.yml")):
    raw = f.read_text()
    wf = yaml.safe_load(raw)
    on = wf.get("on", wf.get(True))  # PyYAML (YAML 1.1) reads the key `on` as True
    if "pull_request_target" in (on or {}):
        bad.append(f"{f.name}: pull_request_target")
    if wf.get("permissions") != {}:
        bad.append(f"{f.name}: workflow permissions not {{}}")
    for line in re.findall(r"uses: (\S+.*)", raw):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+@(<sha>|[0-9a-f]{40}) # v\d+\.x", line):
            bad.append(f"{f.name}: unpinned or uncommented {line}")
    for name, job in wf["jobs"].items():
        who = f"{f.name}:{name}"
        for key in ("timeout-minutes", "permissions"):
            if key not in job:
                bad.append(f"{who}: no {key}")
        uses = [s.get("uses", "") for s in job.get("steps", [])]
        oidc = any("configure-aws-credentials" in u for u in uses)
        if (job.get("permissions", {}).get("id-token") == "write") != oidc:
            bad.append(f"{who}: id-token write without OIDC step, or the reverse")
        for step in job.get("steps", []):
            run = step.get("run")
            if not run:
                continue
            if "github.event." in run:
                bad.append(f"{who}: github.event interpolated in run")
            if "|" in run.replace("||", "") and step.get("shell") != "bash":
                bad.append(f"{who}: pipe without explicit shell: bash (no pipefail)")
            script = re.sub(r"\$\{\{.*?\}\}", "X", run)
            r = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
            if r.returncode:
                bad.append(f"{who}: bash syntax: {r.stderr.strip()}")
    print(f"{f.name}: parsed, {len(wf['jobs'])} jobs")
ci = yaml.safe_load((root / ".github/workflows/pr-ci.yml").read_text())
chain = [ci["jobs"][j].get("needs") for j in ("typecheck", "unit", "dbt")]
if chain != ["lint", "typecheck", "unit"]:
    bad.append(f"pr-ci stage order broken: {chain}")
dep = yaml.safe_load((root / ".github/workflows/deploy.yml").read_text())
if ci["concurrency"]["cancel-in-progress"] is not True or dep["concurrency"]["cancel-in-progress"] is not False:
    bad.append("concurrency: PR must cancel, deploy must not")
yaml.safe_load((root / "ci/profiles.yml").read_text())
print("\n".join(bad) or "all checks passed")
sys.exit(1 if bad else 0)
```

```text
$ python3 check_workflows.py .
deploy.yml: parsed, 3 jobs
pr-ci.yml: parsed, 5 jobs
pr-cleanup.yml: parsed, 1 jobs
all checks passed

# negative control: one timeout removed, deploy concurrency set to cancel
pr-ci.yml:lint: no timeout-minutes
concurrency: PR must cancel, deploy must not
```

The first run of the check failed on `ci-gate`: its `jq` pipe ran under the default `bash -e` shell, which has no `pipefail`. The step now sets `shell: bash`.

Open gaps: no workflow has run on GitHub; `actionlint` was not available; dbt commands were not executed against Redshift; `data_diff.py` and `check_contracts.py` are assumed.

Checked: ran `check_workflows.py` (PyYAML 6.0.3, bash `-n` on every `run:` block, Python 3.13.18) on the files above, its negative control, `json.loads` on both JSON bodies and `jq` on the `ci-gate` expression; GitHub and Redshift behavior not run.
