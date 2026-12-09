# Adapting CI to the project

How to apply rules 1 to 6 of [SKILL.md](../SKILL.md): inventory what exists, map evidence gaps, add only what is missing, in the project's own shape.

## 1. Inventory (read-only)

```bash
ls -a .github/workflows .gitlab-ci.yml Jenkinsfile .circleci .buildkite 2>/dev/null
ls Makefile justfile Taskfile.yml Taskfile.yaml tox.ini noxfile.py .pre-commit-config.yaml 2>/dev/null
ls Dockerfile* docker-compose*.yml compose*.yaml 2>/dev/null
grep -n '^[a-zA-Z0-9_-]*:' Makefile 2>/dev/null | head -40          # make targets
just --list 2>/dev/null; task --list 2>/dev/null
node -e 'console.log(require("./package.json").scripts)' 2>/dev/null
grep -n -E '^\s{2}[a-zA-Z0-9_-]+:\s*$|runs-on:|uses: .*setup-|cache' .github/workflows/*.y*ml 2>/dev/null
gh api repos/{owner}/{repo}/branches/main/protection/required_status_checks --jq '.contexts' 2>/dev/null
```

Record: CI platform, runner labels, the job names that are required checks, how jobs install dependencies (uv, pip, Poetry, npm, pnpm), which caches exist, which task runner wraps commands, how secrets reach jobs (OIDC, environment secrets, repo secrets), and which database the project deploys to.

## 2. Map evidence to jobs

| Evidence the project must have | Where it usually already lives | Add only if missing |
|---|---|---|
| Lint and format | pre-commit, `make lint`, `npm run lint` | A `lint` job calling the same entry point |
| Types | `make typecheck`, `tox -e type`, `npm run typecheck` | A job, or a step in the lint job if the project keeps jobs few |
| Unit tests | `make test`, `tox`, `nox -s tests`, `npm test` | Matrix only over versions the project declares (`requires-python`, `engines`) |
| DB integration | Compose file, Testcontainers in the test suite, a `services:` block | A job with a pinned service container (below) |
| dbt slim build, data diff, contract | dbt job | Steps in the existing dbt job, not a parallel workflow |
| Migration up and down | Migration tool command (`alembic upgrade head`, `flyway migrate`, `dbmate up`) | Step in the DB integration job, against the same service |
| Release artifact | Build or deploy workflow | Artifact upload in the existing build job |

A gate the project already has but that is not enforced (local hook only, job not required, `continue-on-error: true`) is a gap too: the fix is to enforce it, not to add a second copy.

## 3. Match the style

| The project does | The new job does |
|---|---|
| `make <target>` in every step | Add a `make <target>` and call it; the recipe holds the commands |
| `just`, `task`, `tox`, `nox` | Same: a new recipe, environment or session, called from CI |
| Inline `run:` commands | Inline commands in the same order and style |
| `uv` with `setup-uv` | `astral-sh/setup-uv` with `enable-cache: true`, `uv sync --locked`, `uv run <tool>` |
| pip with `actions/setup-python` `cache: pip` | The same setup and cache key; do not introduce uv in a CI change |
| Poetry | `poetry sync` (Poetry 2; `poetry install --sync` on 1.x) with its existing cache; tool migration is a separate PR |
| Self-hosted or labelled runners | The same labels |
| Reusable workflows or composite actions | Call or extend them, do not copy their steps |
| Job ids in kebab-case, names in sentence case | The same |

## 4. DB integration job (GitHub Actions, Postgres or MySQL)

Pin the image to the deploy target's major version. Health checks make the job wait for the server instead of racing it.

```yaml
  db-integration:
    needs: unit
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    permissions: { contents: read }
    services:
      postgres:
        image: postgres:17
        env: { POSTGRES_USER: ci, POSTGRES_PASSWORD: ci, POSTGRES_DB: app }
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U ci -d app"
          --health-interval 5s --health-timeout 5s --health-retries 10
    env:
      DATABASE_URL: postgresql://ci:ci@localhost:5432/app
      TZ: UTC
    steps:
      - uses: actions/checkout@<sha> # v7.x
      - uses: astral-sh/setup-uv@<sha> # v10.x
        with: { enable-cache: true }
      - run: uv sync --locked
      - run: uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head
      - run: uv run pytest -m integration -rs
```

MySQL: `image: mysql:8.4`, `env: { MYSQL_ROOT_PASSWORD: ci, MYSQL_DATABASE: app }`, `--health-cmd "mysqladmin ping -h 127.0.0.1 -pci"`, port 3306, and set `sql_mode` to the production value at session start so strict-mode differences show in CI. Projects that run Testcontainers inside pytest need no `services:` block; the runner's Docker is enough, and the job pins the image in the test code instead.

The integration job fails on any skipped test (`-rs` shows them; assert zero skips from the JUnit XML when the suite skips without Docker).

## 5. Prove the gate

Open the change with one deliberate break (a failing integration test or a migration whose downgrade fails), see the new job go red with that message, then remove the break. Record the red run's id in the PR next to the green one.
