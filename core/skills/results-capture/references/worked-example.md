# Worked example: capturing sprint s3 of the orders pipeline

Ticket 04 of sprint s3 records the as-built architecture, the run outputs and the numbers the sprint changed. Runtime: Python 3.13, `uv` 0.11, stack-diagram from the `engineering-components` plugin, Playwright 1.65.2 pulled by `uv run --with` for rendering. The results page layout itself belongs to `project-standards`; this example covers capturing and checking the inputs it is built from.

## Decisions

| Question | Decision | Source |
|---|---|---|
| Is a capture required? | Yes: project code, so a per-sprint as-built diagram and `results/index.html` are mandatory | `project-standards` sections 4-5 |
| Which diagram? | Topology changed (lookback job added beside the incremental load): stack-diagram | Select the artifact |
| Planned or observed? | Observed: nodes are what `make load` and `make lookback` ran against; the s4 Postgres target is not drawn | Provenance |
| How are runs recorded? | One script runs each command without a shell pipe and appends the progress-table row | Sprint progress table |
| What is inspected? | Both PNGs by eye after a scripted check for missing theme, stale render and size | Inspect every delivered image |

## Diagram commands

```bash
SD="$HOME/.claude/plugins/cache/agent-brain/engineering-components/<version>/skills/stack-diagram"
uv run --no-project python "$SD/scripts/fetch_icons.py" results/s3/icons python sqlite "cron:lucide/clock" "make:lucide/terminal"
uv run --no-project python "$SD/scripts/build.py" results/s3/arch.src.html results/s3/icons results/s3/architecture.html --fonts "$SD/assets/fonts"
uv run --no-project --with playwright==1.65.2 python "$SD/scripts/render_png.py" results/s3/architecture.html results/s3/architecture.png --selector .canvas --scale 2
```

`fetch_icons.py` needs network access to the icon sources; offline it prints `FAIL` per icon and the capture stays open. `render_png.py` writes both `architecture.png` and `architecture-dark.png` unless `--single` is passed. First run on a new machine also needs `uv run --no-project --with playwright==1.65.2 playwright install chromium`.

## Recording runs: `scripts/record_run.py`

A shell line such as `pytest | tee unit.out` records `tee`'s exit code. This script runs the command directly, saves combined output and appends the row:

```python
def main(argv: list[str]) -> int:
    feature, ticket, name, sep, *cmd = argv
    if sep != "--" or not cmd:
        sys.exit(__doc__)
    run_dir = Path("results") / feature / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / f"{name}.out"
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    t0 = time.perf_counter()
    # no shell, no pipe: the recorded exit code is the command's own
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    seconds = time.perf_counter() - t0
    out.write_text(proc.stdout + proc.stderr)
    lines = [" ".join(ln.split()) for ln in (proc.stdout + proc.stderr).splitlines() if ln.strip()]
    last = lines[-1] if lines else "(no output)"
    table = Path("results") / feature / "progress-table.md"
    if not table.exists():
        table.write_text(HEADER)
    shown = " ".join(cmd).replace("|", "\\|")
    with table.open("a") as fh:
        fh.write(
            f"| {started} | {ticket} | `{shown}` | {proc.returncode} | "
            f"{last.replace('|', '/')} ({seconds:.1f} s) | {out.as_posix()} |\n"
        )
    return proc.returncode
```

`datetime.UTC` needs Python 3.11+. Three runs on the scratch copy:

```bash
python3 scripts/record_run.py s3 03 unit -- python3 -m pytest
python3 scripts/record_run.py s3 03 lint -- ruff check .
python3 scripts/record_run.py s3 03 integration -- python3 -m pytest -m integration
```

Produced `results/s3/progress-table.md`:

```markdown
| UTC time | Ticket | Command | Exit | Result | Output |
|---|---|---|---|---|---|
| 2026-11-28T18:12:13Z | 03 | `python3 -m pytest` | 0 | 6 passed in 0.02s (0.3 s) | results/s3/run/unit.out |
| 2026-11-28T18:12:13Z | 03 | `ruff check .` | 0 | All checks passed! (0.0 s) | results/s3/run/lint.out |
| 2026-11-28T18:12:13Z | 03 | `python3 -m pytest -m integration` | 5 | 6 deselected in 0.01s (0.3 s) | results/s3/run/integration.out |
```

The third row is the finding: pytest exit 5 means no tests were collected, so the integration suite does not exist yet. A summary that said "integration: no failures" would have been false. It is recorded as an open gap, not as a pass.

## Checking the PNG pair before looking at it

```python
def problems(source: Path, light: Path, min_width: int) -> list[str]:
    dark = light.with_name(f"{light.stem}-dark{light.suffix}")
    found = [f"missing {p}" for p in (light, dark) if not p.exists()]
    if found:
        return found
    for png in (light, dark):
        width, height = size(png)  # big-endian ints from the IHDR chunk, bytes 16-24
        if width < min_width:
            found.append(f"{png.name} is {width}x{height}, below {min_width} px wide")
        if png.stat().st_mtime < source.stat().st_mtime:
            found.append(f"{png.name} is older than {source.name}; re-render")
    if hashlib.sha256(light.read_bytes()).digest() == hashlib.sha256(dark.read_bytes()).digest():
        found.append("light and dark PNGs are identical; the theme did not switch")
    return found
```

Exercised on generated PNGs: a good pair prints `ok`; a copied pair after editing the source prints `architecture.png is older than architecture.html; re-render` and `light and dark PNGs are identical; the theme did not switch`; a missing dark file and an 800 px render are each reported. The script does not replace looking: it catches the cases where looking at one file would miss the other.

## Produced artifact: the evidence index

From the [evidence index template](../assets/templates/evidence-index.md):

```markdown
# Results: s3 late data (2026-11-28)
Capture trigger: project code (project-standards 4-5); topology changed (lookback job)
Project / revision / environment: orders-pipeline / merge of tickets 01-03, arch.src.html digest in results/s3/arch.src.sha256 /
  Python 3.13.18, SQLite 3.45.1, uv 0.11.32, Playwright 1.65.2 Chromium
## Artifacts
| Question answered | Source | Rendered output | Command | Observed/planned | Inspected by |
|---|---|---|---|---|---|
| What runs where after s3? | results/s3/arch.src.html | results/s3/architecture.png, architecture-dark.png | render_png.py ... --selector .canvas --scale 2 | observed | orchestrator 2026-11-28, both themes |
| Do unit checks pass on the merge? | tests/ | results/s3/run/unit.out | record_run.py s3 03 unit -- python3 -m pytest | observed | data-reviewer |
## Measurements
| Metric and unit | Interval/sample | Source command/output | Actual value |
|---|---|---|---|
| unit tests passed | one run, merged revision | results/s3/run/unit.out | 6 |
| integration tests collected | one run | results/s3/run/integration.out | 0 (pytest exit 5) |
| late rows reloaded by lookback | seeded replay | not yet run | unknown |
## Limitations and next action
Integration suite empty: ticket 03 owner adds it, then rerun record_run.py s3 03 integration. Lookback metric unknown until then.
```

`unknown` stays `unknown`; the page generated from this index shows the gap instead of a zero.

Checked: ran `record_run.py` (three commands above) and `check_pngs.py` (good pair, stale and identical pair, missing dark, narrow render) with Python 3.13.18 on a scratch copy; `ruff check`, `ruff format --check` and `pyright` on both. The stack-diagram commands were not run (no network for icons, no Chromium here).
