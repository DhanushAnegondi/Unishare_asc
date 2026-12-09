# Worked example: daily ingestion and analytics service on AWS

Every command below was run in the session that wrote this file; outputs are pasted, trimmed only where marked. What was not run is listed at the end.

## The request

"A small team is building a daily ingestion and analytics service. They develop on Windows laptops with WSL2 and 16 GB RAM and deploy to AWS."

## 1. Profile the machine

The machine probe ran in the agent's container, not on the team's laptop:

```
$ node scripts/machine-profile.js --brief
linux Ubuntu 24.04.5 LTS x64 | 4 cpu | ram 14.4/15.7GB free | disk 23.6GB free | vm | gpu:none | tools: node 22.23.5, python 3.13.18, python3 3.13.18, uv 0.11.32, pip 24.0, docker 29.9.3, java 21.0.13.1, go 1.24.7, rustc 1.97.0, cargo 1.97.0, bun 1.4.4, pnpm 10.28.0, npm 10.9.9, git 2.43.0, psql 16.15 | missing: py, podman, deno, terraform, tofu, kubectl, duckdb, spark-submit
```

Excerpt of the JSON form (`disk.path` replaced by `<repo>`):

```json
{
  "os": { "platform": "linux", "type": "Linux", "release": "6.18.44-fc-v880", "version": "Ubuntu 24.04.5 LTS" },
  "arch": "x64",
  "cpu": { "model": "Intel(R) Xeon(R) Processor @ 2.10GHz", "count": 4 },
  "memory": { "totalGB": 15.7, "freeGB": 14.4, "cgroupLimitGB": null },
  "disk": { "path": "<repo>", "freeGB": 23.6, "totalGB": 252 },
  "environment": { "wsl": false, "wslVersion": null, "container": null, "virtualMachine": true },
  "gpu": { "nvidiaSmi": false, "nvidia": null, "appleSilicon": false, "rosetta": false }
}
```

This container is a Linux VM, not the team's laptop. So the laptop facts are assumptions until a team member runs the probe inside WSL2 and pastes the output. Expect `"wsl": true`, `"wslVersion": 2`, and a `memory.totalGB` below 16, because WSL2 runs in a VM sized by `.wslconfig`. Use that number, not the 16 GB on the box. Also check that `disk.path` sits under the Linux home directory and not under `/mnt/c`. File access across the `/mnt/c` mount is much slower than inside the Linux file system, so a repo there distorts every benchmark.

The first first-hand finding came from the probe itself: `java -version` printed a `Picked up JAVA_TOOL_OPTIONS ... 127.0.0.1` line first, and an early version of the script reported Java as `127.0.0`. The script now skips those lines (see the failure modes).

## 2. Pin the job

| Dimension | Value | Status |
|---|---|---|
| Workload | Pull vendor API plus S3 file drops once a day, clean, load, build about 10 analytics models | given |
| Scale | About 2M rows and 1 GB raw per day, growing 30% a year | assumed: confirm with the vendor contract |
| Freshness | Marts ready by 07:00 local time | assumed |
| Deploy target | AWS; one daily batch, no always-on service | given (AWS), assumed (no service) |
| Team | 3 people: all write Python and SQL; one has shipped PySpark on EMR and Airflow; nobody has used DuckDB, Dagster or SQLMesh | assumed: replace with names |
| Budget | Small; no platform team | assumed |
| Lifetime | 3 years | assumed |

## 3 to 5. Candidates, version checks and the matrix for the compute engine

The decision depends on two version facts (does the current major install on the team's Windows laptops, and on which Python), so step 4 applies. One package-manager command each, no web pages:

```
$ pip index versions duckdb | head -2
duckdb (2.0.1)
Available versions: 2.0.1, 2.0.0, 1.5.6, 1.5.5, ...
$ pip index versions polars | head -1
polars (2.2.0)
$ pip download duckdb==2.0.1 --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.12 -d wh
Saved ./wh/duckdb-2.0.1-cp312-abi3-win_amd64.whl
$ pip download duckdb==2.0.1 --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.10 -d wh
ERROR: No matching distribution found for duckdb==2.0.1
```

(`pip index versions` also prints an "experimental" warning, trimmed here.) So DuckDB 2.0.1 ships a Windows wheel, but not for Python 3.10.

The same floor showed up in the environment. The first `uv venv` picked a uv-managed Python 3.10.20, not the system 3.13.18, and the install failed:

```
Because the current Python version (3.10.20) does not satisfy Python>=3.11.0 and duckdb==2.0.1 depends on Python>=3.11.0, we can conclude that duckdb==2.0.1 cannot be used.
```

The fix is to pin `requires-python = ">=3.12"` in `pyproject.toml` and add a `.python-version`. Without the pin, an unpinned install silently resolved DuckDB 1.5.6, Polars 2.0.0 and pandas 2.3.3.

Benchmark on this container, not the laptop. The data is 20M synthetic order rows, a 312 MB Parquet file, with one group-by (`sku_id`, count, sum). Each engine ran 3 times and the best run counts. Scripts were in the scratch folder and are not shipped.

```
duckdb  best_of_3=0.05s peak_rss=99MB
polars  best_of_3=0.09s peak_rss=196MB
pandas  best_of_3=9.53s peak_rss=4997MB
pyspark 4.3.0 best_of_3=1.14s (driver 4g; JVM start not counted)
wall incl JVM start: 14.873277929s
```

PySpark also warned: "PySpark does not yet fully support pandas >= 3.0.0". That warning counts against it in a stack where pandas 3 shows up through other packages.

Gates: all four run on Linux x64, which is what WSL2 runs, and all have OSI licences. pandas fails risk rule 8. A 5 GB peak at 20M rows is more than half of a WSL2 VM on a 16 GB laptop, so it is out for local development at this scale.

| Candidate | Fit x3 | Speed x2 | Maintenance x2 | Ops x2 | Team x1 | Exit x1 | Total /55 |
|---|---|---|---|---|---|---|---|
| PySpark 4.3.0 on EMR or Glue (the team's default) | 2: 1 GB/day needs no cluster | 2: 15 s JVM start, 4 GB driver | 5 | 2: a cluster or Glue job to run | 4: one person shipped it | 5 | 33 |
| DuckDB 2.0.1 (2.0.0 LTS on 2026-10-21) | 5 | 5 | 4: foundation plus a company, LTS to 2027-10 | 5: in-process in one container task | 3: SQL is known | 5: Parquet and Iceberg | 51 |
| Polars 2.2.0 | 4 | 5 | 4: one company, frequent releases (baseline, unverified) | 5 | 2: new API | 5 | 47 |
| pandas 3.1.1 | out (rule 8) | | | | | | |

DuckDB and Polars are within 10% (51 and 47). The tie-break picks DuckDB, because its SQL is the language of the dbt models and of Athena.

## 6. Output per layer

```
Layer: compute engine for ingestion
Pick: DuckDB 2.0.1 (from `pip index versions duckdb`; Windows wheel confirmed for Python 3.12 with `pip download --platform`)
Runner-up: Polars 2.2.0 - lost on team fit: a second dataframe API next to SQL everywhere else
Default is right when: daily raw passes about 100 GB, or the team already runs EMR for other jobs
Reverse if: the job's p95 runtime exceeds 30 min, or peak memory exceeds 70% of the task's limit at measured volume
```

| Layer | Candidates (default first) | Pick | Runner-up and why it lost | Default right when | Reverse if |
|---|---|---|---|---|---|
| Python env | pip 26.3 + venv; uv 0.13.10; Poetry 2.5.2 | uv, version pinned in CI, `requires-python >= 3.12` | Poetry: slower, and it does not install Python itself, which was the bug above | The base image allows only pip | uv has no release for 6 months |
| Table format | Parquet with Hive partitions; Iceberg 1.12.0; Delta 4.4.1 | Iceberg written by Athena (engine version 3 `MERGE INTO`) | Plain Parquet: a rerun rewrites a partition with no atomic swap, so readers can see half a day. Delta: Athena and Glue are Iceberg-native here, and there is no Databricks | Write-once archive with one reader | none expected; the format is a one-way door, so it gets an ADR |
| Transformation | dbt Core 1.12.7 + dbt-athena 1.11.2 (2026-11-17); SQLMesh 0.236.4; plain SQL steps | **Default wins: dbt Core** | SQLMesh's virtual environments pay off with many large incremental models; this project has about 10 models. Its release pace is slower than dbt-core's and its steward changed in 2026 (baseline, unverified) | here | more than 50 models, and full dev rebuilds cost more than an hour a day |
| Orchestration | Airflow 3.4.0 on MWAA; Dagster 1.13.31; EventBridge Scheduler + Step Functions | EventBridge Scheduler starting a Step Functions state machine | Airflow on MWAA: an always-on environment for one 4-step daily job. Its price is unverified, so the ops score rests on "always on", not on dollars | 5 or more pipelines, or weekly partition backfills: then Airflow 3, which one team member knows | the same trigger |
| Infrastructure as code | Terraform 1.17.2 (BUSL-1.1); OpenTofu 1.13 (MPL-2.0); AWS CDK | OpenTofu: same HCL and providers, state encryption built in | Terraform: within 10%; it lost only on licence and state encryption | You use HCP Terraform, Sentinel, or a module that supports only Terraform | a provider feature you need ships for Terraform only |
| CI | GitHub Actions; GitLab CI; Buildkite | **Default wins: GitHub Actions**, with OIDC to AWS | n/a | here | the code moves off GitHub |

pyiceberg 0.12.0 is pre-1.0. Risk rule 2 keeps it off the write path: Athena writes, and pyiceberg is used only to read tables in tests.

## 7. Record

In the team's repo this goes in `docs/adr/0001-stack.md`: the job table, the matrix, each layer's output block, the versions and the check date. The table format row is marked as a one-way door. Not written here, because there is no target repo in this example.

## Not run, and why

- The probe was not run on Windows or inside WSL2, because no Windows host was available. The Windows branch (PATHEXT lookup, `.cmd` shims through `cmd.exe`, the Store python alias) is untested.
- The benchmark did not run on the laptop, and it used one query shape on synthetic data. Treat the numbers as ratios, not as a forecast.
- No AWS calls were made: Athena, Step Functions, MWAA and pricing were not exercised. Athena's `MERGE INTO` on Iceberg (engine version 3) is baseline knowledge, unverified here.
- Contributor counts and release cadence are baseline knowledge, marked unverified; the skill does not browse for them.
