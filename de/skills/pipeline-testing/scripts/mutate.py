from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sql_mutants import OPERATORS, Mutant, find_mutants

TESTS_FAILED = 1
IGNORED = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".git", ".venv")


def literal_mutant(name: str, before: str, after: str, text: str) -> Mutant:
    if text.count(before) != 1:
        raise SystemExit(f"{name}: text must occur exactly once in the target, found {text.count(before)}: {before!r}")
    start = text.index(before)
    return Mutant(name, "edit", text.count("\n", 0, start) + 1, before, after, start, start + len(before))


def edit_mutants(specs: list[str], edits_file: Path | None, text: str) -> list[Mutant]:
    found = []
    for index, spec in enumerate(specs, 1):
        if "=>" not in spec:
            raise SystemExit(f"--edit needs OLD=>NEW, got {spec!r}")
        before, after = spec.split("=>", 1)
        found.append(literal_mutant(f"edit-{index}", before, after, text))
    if edits_file is not None:
        for row in json.loads(edits_file.read_text(encoding="utf-8")):
            found.append(literal_mutant(row["id"], row["before"], row["after"], text))
    return found


def run_tests(workdir: Path, command: list[str], timeout: int) -> tuple[int, str, list[str]]:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        done = subprocess.run(command, cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return -1, "timeout", []
    output = (done.stdout + done.stderr).strip().splitlines()
    failed = [line.split()[1] for line in output if line.startswith(("FAILED ", "ERROR ")) and len(line.split()) > 1]
    return done.returncode, output[-1] if output else "", failed


def verdict(code: int) -> str:
    if code == TESTS_FAILED:
        return "killed"
    if code == 0:
        return "survived"
    return "error"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Apply each mutant to a copy of ROOT and run the test command; a kill is exit code 1 only."
    )
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--target", type=Path, required=True, help="file to mutate, relative to ROOT")
    parser.add_argument("--ops", default="", help=f"SQL operator classes: {','.join(OPERATORS)}, or 'all'")
    parser.add_argument("--edit", action="append", default=[], help="literal mutant OLD=>NEW, repeatable")
    parser.add_argument("--edits", type=Path, help='JSON list of {"id", "before", "after"} literal mutants')
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("command", nargs=argparse.REMAINDER, help="test command after --")
    args = parser.parse_args(argv)
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("give the test command after --")
    text = (args.root / args.target).read_text(encoding="utf-8")
    ops = list(OPERATORS) if args.ops == "all" else [op for op in args.ops.split(",") if op]
    mutants = [*find_mutants(args.target, text, ops), *edit_mutants(args.edit, args.edits, text)]
    if not mutants:
        parser.error("no mutants: name --ops or --edit")
    with tempfile.TemporaryDirectory() as scratch:
        workdir = Path(scratch) / "work"
        shutil.copytree(args.root, workdir, ignore=IGNORED)
        target = workdir / args.target
        code, tail, failed = run_tests(workdir, command, args.timeout)
        print(json.dumps({"id": "baseline", "exit": code, "verdict": "green" if code == 0 else "red", "tail": tail,
                          "failed": failed}))
        if code != 0:
            return 2
        survivors = errors = 0
        for mutant in mutants:
            target.write_text(mutant.apply(text), encoding="utf-8", newline="")
            code, tail, failed = run_tests(workdir, command, args.timeout)
            result = verdict(code)
            survivors += result == "survived"
            errors += result == "error"
            print(json.dumps({"id": mutant.id, "op": mutant.op, "line": mutant.line, "before": mutant.before,
                              "after": mutant.after, "exit": code, "verdict": result, "tail": tail,
                              "failed": failed}))
        target.write_text(text, encoding="utf-8", newline="")
    print(json.dumps({"id": "summary", "mutants": len(mutants), "killed": len(mutants) - survivors - errors,
                      "survived": survivors, "errors": errors}))
    return 0 if survivors == errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
