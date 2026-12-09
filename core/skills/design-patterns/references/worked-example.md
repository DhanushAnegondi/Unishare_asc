# Worked example: refactor an ingestion script to a source registry, a retry decorator and injected I/O

Rule numbers refer to [SKILL.md](../SKILL.md). The code is shipped and runs: `assets/example/ingest_before.py`, `assets/example/ingest_after.py` and `assets/example/test_ingest.py`. The repo test `tests/test_pattern_skills.py` runs them with the standard library.

## Input situation

An order-ingestion job reads CSV, JSON lines or an HTTP API and writes JSON lines. A second team wants to add an S3 source next sprint. Today every change touches one function, and nothing can be tested without patching globals.

```python
CONFIG = {
    "source_type": os.environ.get("SOURCE_TYPE", "csv"),
    "location": os.environ.get("SOURCE_LOCATION", "orders.csv"),
    "output": os.environ.get("OUTPUT_PATH", "orders.jsonl"),
    "max_retries": int(os.environ.get("MAX_RETRIES", "3")),
}


def load_records():
    st = CONFIG["source_type"]
    if st == "csv":
        with open(CONFIG["location"], encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    elif st == "jsonl":
        with open(CONFIG["location"], encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
    elif st == "http":
        attempt = 0
        while True:
            try:
                with urllib.request.urlopen(CONFIG["location"], timeout=10) as resp:
                    rows = json.load(io.TextIOWrapper(resp, encoding="utf-8"))["items"]
                break
            except urllib.error.URLError:
                attempt += 1
                if attempt >= CONFIG["max_retries"]:
                    raise
                time.sleep(2 ** attempt)
    else:
        raise ValueError("unknown source " + st)
    out = []
    for r in rows:
        out.append({"order_id": str(r["id"]), "amount_cents": int(round(float(r["amount"]) * 100)), "source": st})
    return out
```

Forces found (rule 1): three variants chosen by config, a fourth coming from another team; the same retry policy will be needed by the S3 source; tests need fakes for files, HTTP and sleep; config is read at import, so a bad `MAX_RETRIES` crashes any module that imports this one.

## Step 1: pin behaviour before moving code (rule 3)

The only seam in the legacy code is patching. The harness patches `CONFIG`, `urllib.request.urlopen` and `time.sleep`, and returns an `Outcome` (lines written, error raised, sleeps, HTTP calls). Six scenarios, expected values worked out by hand:

| Scenario | Expected (hand-derived) |
|---|---|
| CSV `19.99`, `5`, `0.125` | cents 1999, 500, 12. `0.125 * 100 = 12.5` rounds half to even: a quirk, pinned |
| JSON lines with a blank line, int and string ids | blank line skipped; ids become strings |
| HTTP fails twice then succeeds | 3 calls; sleeps `[2, 4]` |
| HTTP always fails, `MAX_RETRIES=3` | `URLError` raised after 3 calls; sleeps `[2, 4]`; nothing written |
| HTTP 404 then success | 2 calls: `HTTPError` subclasses `URLError`, so a 404 is retried. Quirk, pinned |
| Source `ftp` | `ValueError` containing `unknown source ftp`; no I/O |

Run against the legacy code only (`DRIVERS = {"before": run_before}`):

```
$ python -m pytest -q test_ingest.py -k "csv or jsonl or http or unknown_source_is"
6 passed, 6 deselected in 0.14s
```

The two quirks stay as they are in this change. Fixing them changes behaviour and gets its own diff and test.

## Step 2: the refactor, one move at a time

1. Typed config: `IngestConfig`, `@dataclass(frozen=True, slots=True)`, validated in `__post_init__`, built by `from_env(env)` in `main`, not at import. Same variable names and defaults. A builder was not needed: four fields, no cross-field rules beyond range checks.
2. Injected I/O: `IngestIO` holds four callables (`read_text`, `http_get`, `write_text`, `sleep`). `real_io()` wires the real ones; tests pass plain lambdas.
3. Retry as a decorator, applied where the policy is known:

```python
def retry(*, attempts: int, retry_on: tuple[type[Exception], ...],
          base_delay_seconds: float, sleep: Callable[[float], None]) -> Callable[[Callable[P, R]], Callable[P, R]]:
    def decorate(fn: Callable[P, R]) -> Callable[P, R]:
        @wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            attempt = 1
            while True:
                try:
                    return fn(*args, **kwargs)
                except retry_on:
                    if attempt >= attempts:
                        raise
                    sleep(base_delay_seconds * 2 ** (attempt - 1))
                    attempt += 1
        return wrapper
    return decorate
```

   `base_delay_seconds=2.0` reproduces the old `2 ** attempt` delays (2, 4). Jitter would be better and is a behaviour change, so it waits for its own change.
4. Strategy as functions: `read_csv`, `read_jsonl`, `read_http`, each `(IngestConfig, IngestIO) -> Iterable[Row]`, typed by the alias `SourceReader`. No class per source: each has one method and no state.
5. Registry: `SourceRegistry` maps name to reader, rejects a duplicate name and lists known names in the error. `UnknownSourceError` subclasses `ValueError`, so callers that caught `ValueError` still work. `default_registry()` builds it fresh; there is no module-level registry.
6. Composition root:

```python
def ingest(config: IngestConfig, registry: SourceRegistry, effects: IngestIO) -> int:
    reader = registry.get(config.source_type)
    records = [to_record(row, config.source_type) for row in reader(config, effects)]
    effects.write_text(config.output, "".join(json.dumps(record) + "\n" for record in records))
    return len(records)


def main(env: Mapping[str, str] | None = None) -> int:
    config = IngestConfig.from_env(os.environ if env is None else env)
    ingest(config, default_registry(), real_io())
    return 0
```

The S3 team now writes `read_s3` and one `registry.register("s3", read_s3)` line in `default_registry`; `ingest` does not change (pinned by `test_a_new_source_plugs_in_without_editing_ingest`).

## Step 3: same scenarios against both versions

`run_after` hands in fakes, no patching. `DRIVERS` gains `"after"`, and six unit tests cover the new seams (duplicate registration, error lists known sources, a new source plugs in, retry ignores other errors, two config errors).

```
$ python -m pytest -q -p no:cacheprovider test_ingest.py
12 passed in 0.16s
$ mypy --strict ingest_after.py test_ingest.py
Found 10 errors in 1 file (checked 2 source files)   # all in ingest_before.py, which has no annotations
$ python -m unittest tests.test_pattern_skills       # from the repo root, stdlib only
Ran 6 tests ... OK
```

Real I/O smoke, outside the tests: both scripts run against a CSV file and against `python -m http.server` on 127.0.0.1; `cmp` showed identical output files.

## Mutation: proof the tests can fail

| Mutation in `ingest_after.py` | Result |
|---|---|
| `if attempt >= attempts:` to `if attempt > attempts:` | `test_http_gives_up_after_max_attempts` fails: `assert (4, [2.0, 4.0, 8.0]) == (3, [2, 4])`, message `after` |
| `2 ** (attempt - 1)` to `2 ** attempt` | `test_http_retries_with_backoff_then_succeeds` and `test_http_gives_up_after_max_attempts` fail |

Both mutations are re-applied on every run of `tests/test_pattern_skills.py`, so the proof does not rot.

## Patterns rejected (rule 6)

| Pattern | Why not |
|---|---|
| Template Method (`BaseSource` with `fetch` and `parse` hooks) | The three sources share only `to_record`, which is a plain function. A base class would couple them for no reuse |
| Class per source behind a `Source` Protocol | One method and no state per source; a `Callable` alias is the same seam with less code |
| Builder for config | Four fields with defaults; `from_env` plus `__post_init__` covers validation |
| Plugin factory via `entry_points` | No source lives in another package yet. Add it when the S3 reader ships as its own distribution |
| Repository or Sink port for the output | One sink. `write_text` is injected; a `Sink` Protocol arrives with a second sink (a table) |
| Observer for metrics | No second consumer of "records ingested"; the return value is enough |
| Singleton registry | Global state; tests would share registrations. Built at the composition root instead |

## What was not run

Windows and macOS (Linux only; the code uses `pathlib`, `encoding="utf-8"` and no shell). `real_io` is covered by the smoke runs, not by the unit tests, by design: it is the thin shell.
