# Finding dependents, per surface

Recipes for [SKILL.md](../SKILL.md) rule 3. `rg` is ripgrep; with only git available, `git grep -n -w <pattern>` searches the same tracked files. Run every search from the repo root, and against the base branch too when a name was removed (`git grep -n -w <name> <base>`) so you see who used it before the change.

## Code

| Changed | Search | Notes |
|---|---|---|
| Python function, class, constant | `rg -n -w <name> --type py`; then `rg -n -w <name>` without the type filter for YAML, SQL and notebooks | Methods: search `\.<method>\(`; a common method name (`run`, `load`) needs the class name in the same file to count |
| Python module moved or renamed | `rg -n "(from|import) <pkg>\.<module>\b"` and `rg -n "from <pkg> import .*\b<module>\b"` | Also `importlib.import_module("...")`, entry points in `pyproject.toml` (`[project.scripts]`, `[project.entry-points]`), Airflow `python_callable` paths |
| CLI command or flag | `rg -n -- "--<flag>"` across `Makefile`, `justfile`, workflows, DAGs, Dockerfiles, runbooks | A flag used by a scheduler is an API: renaming it breaks the job at run time, not at deploy |
| HTTP route or event payload | Route string, schema name, and the client package that wraps it | Consumers outside the repo: name them or write "unknown" |
| TypeScript export | `rg -n "\b<name>\b" --type ts` and the package's `exports` map | Re-exports through `index.ts` hide direct imports |

## Data

| Changed | Search | Notes |
|---|---|---|
| Table or view | `rg -n -i "\b<schema>\.<table>\b"` and `rg -n -i -w <table>` in `*.sql`, `*.py`, `*.yml` | Quoted forms: `"<schema>"."<table>"`, backticks in MySQL and Spark |
| Column | `rg -n -i -w <column>` in SQL, dbt YAML (`columns:`), Pydantic models, Spark schemas, contract files | `select *` consumers pick up a new column and break on a removed one: search for `select \*` from the table |
| dbt model | `rg -n "ref\(\s*['\"]<model>['\"]"`; `dbt ls --select <model>+ --resource-type model exposure` when dbt is installed | Exposures, semantic models and metrics list downstream dashboards |
| dbt source | `rg -n "source\(\s*['\"]<source>['\"]\s*,\s*['\"]<table>['\"]"` | The loader that writes the source table is upstream: check its schema matches |
| Spark job output path or table | Path string or table name in jobs, DAGs, Glue or EMR step definitions, Terraform | A partition column change rewrites the layout: every reader with a partition filter is affected |
| Migration | Every object it alters, by the table and column rows above | Lock and rewrite cost: `ALTER TABLE ... ADD COLUMN ... DEFAULT` with a volatile default rewrites the table on Postgres; MySQL `ALGORITHM=INSTANT` covers only some changes |

## Schedules, config and delivery

| Changed | Search | Notes |
|---|---|---|
| DAG, cron, workflow `schedule:` | Job id, task ids, `ExternalTaskSensor` and asset or dataset names that wait on it | Changing a schedule moves data freshness for every downstream SLA |
| Env var, secret name, config key | `rg -n -w <KEY>` across code, `.env.example`, Helm values, Terraform, workflow `env:` | A renamed key with a default silently uses the default in prod |
| CI workflow or gate | Branch protection's required check names; other workflows using `workflow_run` or `needs:` | Renaming a job removes a required check and blocks every PR |
| Dockerfile, base image, lockfile | Every image built from it; jobs pinned to its tag | A base image bump changes the runtime of every job that uses it |

## Done when

Each changed surface has a line in the PR section: the dependents found, "none found by <search>", or "unknown: <who can confirm>". The script output of `blast_radius.py` covers Python symbols, modules, tables written and dbt models; the rows above cover what it cannot see.
