# Tool notes

Baseline: the versions in the table. Project lock files win. Rule numbers refer to [SKILL.md](../SKILL.md).

| Tool | Version | What changed or matters now |
|---|---|---|
| pytest | 9.2.0 | Native TOML config: `[tool.pytest]` in `pyproject.toml` (9.0); do not mix it with `[tool.pytest.ini_options]`. `strict = true` turns on `strict_config`, `strict_markers`, `strict_xfail`, `strict_parametrization_ids`. Python 3.9 dropped (9.0). In 9.2, `ids`, `scope` and `indirect` of `parametrize` are keyword-only, and `strict_markers` also checks names in `-m` expressions |
| Hypothesis | 6.170.23 | Defaults: `max_examples=100`, `deadline=200 ms`. When `CI` is set, the `ci` profile is active: `derandomize=True`, `deadline=None`, `database=None`. Register your own profile for local runs |
| pytest-randomly | 5.1.0 | Shuffles test order and reseeds `random` per test; prints the seed. Rerun a failing order with `pytest --randomly-seed=<n>` (or `last`). Both example suites passed under it |
| testcontainers (Python) | 4.15.0 | `from testcontainers.postgres import PostgresContainer`, `from testcontainers.mysql import MySqlContainer`; `with PostgresContainer("postgres:17.2") as pg:`; `pg.get_connection_url(driver=None)` for psycopg 3. Needs a Docker-compatible daemon; in CI prefer service containers |
| mutmut | 3.9.0 | Config `[tool.mutmut]` with `source_paths`; runs pytest; `mutmut run`, `mutmut results`, `mutmut show <id>`, `mutmut browse`. Needs `fork`: on Windows run it in WSL |
| Vitest | 5.1.2 | Needs Node 22.12+ and Vite 6.4+. `clearMocks` now defaults to `true`; `vi.mock` inside a nested scope throws; unawaited `resolves`, `rejects` and `toMatchFileSnapshot` fail the test; `-t` matches the full name joined by `' > '`; artifacts and the HTML report go to `.vitest/`; config files are no longer looked up in parent folders |
| fast-check | 4.11.0 | `fc.assert(fc.property(arb, predicate))`; runner-agnostic. `@fast-check/vitest` (0.6.0) adds `test.prop` |
| Playwright Test | 1.65.1 | `getByRole` locators, web-first `expect`, a setup project for sign-in state, `--shard=1/3`; retries off by default, and a test that passes on retry is reported `flaky` |
| StrykerJS | 10.1.1 | `@stryker-mutator/vitest-runner`; `coverageAnalysis` defaults to `perTest`; `thresholds` default `{ high: 80, low: 60, break: null }`, so set `break` to gate; `incremental: true` stores results in `reports/stryker-incremental.json` |
| TypeScript | 7.0.2 | Native compiler; `tsc --strict --noEmit` behaved the same as 5.9.3 on the snippets in `design-patterns` |

## Config that was run

`pyproject.toml` used for the mutmut run in the [worked example](worked-example.md):

```toml
[tool.pytest]
pythonpath = ["src"]
testpaths = ["tests"]

[tool.mutmut]
source_paths = ["src/"]
```

Hypothesis profile, registered in `test_checkout_properties.py` and selected with `pytest --hypothesis-profile=ci`:

```python
settings.register_profile("ci", max_examples=200, deadline=None, derandomize=True, database=None)
```

Vitest 5 plus fast-check plus StrykerJS on a 2-line `subtotal` module (`npx vitest run`, then `npx stryker run`):

```ts
// vitest.config.ts
import { defineConfig } from 'vitest/config';
export default defineConfig({ test: { sequence: { shuffle: true } } });
```

```json
{ "testRunner": "vitest", "mutate": ["total.ts"], "incremental": true,
  "thresholds": { "high": 90, "low": 80, "break": 80 }, "reporters": ["clear-text"] }
```

## Config not run here

No container runtime or browser download in this environment, so these were not executed.

CI service containers (GitHub Actions syntax), pinned to the production versions; the suite reads connection settings from the environment and fails, not skips, when they are absent:

```yaml
services:
  postgres:
    image: postgres:17.2
    env: { POSTGRES_PASSWORD: test, POSTGRES_DB: app }
    ports: ["5432:5432"]
    options: --health-cmd "pg_isready -U postgres" --health-interval 2s --health-retries 30
  mysql:
    image: mysql:8.4.3
    env: { MYSQL_ROOT_PASSWORD: test, MYSQL_DATABASE: app }
    ports: ["3306:3306"]
    options: --health-cmd "mysqladmin ping -ptest" --health-interval 2s --health-retries 30
```

Testcontainers, same tags, for local runs:

```python
from testcontainers.mysql import MySqlContainer
from testcontainers.postgres import PostgresContainer


def test_orders_repository_against_postgres() -> None:
    with PostgresContainer("postgres:17.2") as pg:
        url = pg.get_connection_url(driver=None)
        ...  # build the real adapter on url; run the same contract tests as the fake


def test_orders_repository_against_mysql() -> None:
    with MySqlContainer("mysql:8.4.3") as my:
        ...  # my.get_container_host_ip(), my.get_exposed_port(3306), my.username, my.password
```

```ts
// playwright.config.ts
import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  retries: process.env.CI ? 2 : 0,          // labels flakes; the flaky report is reviewed, not ignored
  use: { trace: 'on-first-retry' },
  projects: [
    { name: 'setup', testMatch: /auth\.setup\.ts/ },
    { name: 'chromium', use: { ...devices['Desktop Chrome'], storageState: 'playwright/.auth/user.json' }, dependencies: ['setup'] },
  ],
});
```
