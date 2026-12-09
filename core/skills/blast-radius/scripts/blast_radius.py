"""Draft the "Blast radius" section of a PR body from the diff against a base ref.

Lists changed files by surface, extracts changed top-level Python symbols (via ast, with the
merge-base version for removed code) and SQL tables written or read by the changed statements,
then searches every tracked file for other references. The output is a draft: text search finds
candidates, a person confirms each one.

Run: python blast_radius.py [BASE] [--repo PATH] [--max-hits N]   (standard library only, Python 3.10+)
Exit: 0 draft printed, 2 git or usage error.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_FILE_BYTES = 1_000_000
STOP_SYMBOLS = {"main", "run", "setup", "teardown", "app", "cli", "config", "logger", "log", "init"}
SQL_NOISE = {
    "select",
    "lateral",
    "unnest",
    "values",
    "dual",
    "only",
    "table",
    "if",
    "exists",
    "jinja",
    "set",
    "of",
    "nowait",
    "skip",
}
IDENT = r'(?:[A-Za-z_][\w$]*|"[^"]+"|`[^`]+`)'
NAME = rf"({IDENT}(?:\.{IDENT}){{0,2}})"
WRITE_RE = re.compile(
    r"\b(?:insert\s+(?:overwrite\s+)?(?:into\s+)?(?:table\s+)?|replace\s+into\s+|(?<!do )(?<!key )(?<!for )update\s+|delete\s+from\s+"
    r"|merge\s+into\s+|truncate\s+(?:table\s+)?|alter\s+table\s+(?:if\s+exists\s+)?(?:only\s+)?"
    r"|create\s+(?:or\s+replace\s+)?(?:temp(?:orary)?\s+|unlogged\s+)?(?:table|view|materialized\s+view)\s+"
    r"(?:if\s+not\s+exists\s+)?|drop\s+(?:table|view|materialized\s+view)\s+(?:if\s+exists\s+)?"
    r"|create\s+(?:unique\s+)?index\s+(?:concurrently\s+)?(?:if\s+not\s+exists\s+)?[\w\"]+\s+on\s+(?:only\s+)?)" + NAME,
    re.IGNORECASE,
)
READ_RE = re.compile(r"\b(?:from|join|using)\s+" + NAME, re.IGNORECASE)
CTE_RE = re.compile(
    r"(?:\bwith(?:\s+recursive)?|,)\s*" + NAME + r"\s+as\s*(?:not\s+)?(?:materialized\s*)?\(", re.IGNORECASE
)
DESTRUCTIVE_RE = re.compile(r"\b(?:drop\s+(?:table|view|column|schema)|truncate|delete\s+from)\b", re.IGNORECASE)
REF_RE = re.compile(r"""\bref\(\s*(?:['"][\w-]+['"]\s*,\s*)?['"]([\w-]+)['"]""")
SOURCE_RE = re.compile(r"""\bsource\(\s*['"]([\w-]+)['"]\s*,\s*['"]([\w-]+)['"]""")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

SURFACES = [  # first match wins
    ("tests", re.compile(r"(^|/)(tests?|spec)/|(^|/)test_[^/]*\.py$|_test\.py$")),
    (
        "migrations",
        re.compile(
            r"(^|/)(migrations?|alembic/versions|db/migrate|flyway|liquibase)/|(^|/)V\d+__[^/]*\.sql$", re.IGNORECASE
        ),
    ),
    (
        "ci",
        re.compile(
            r"^\.github/workflows/|^\.gitlab-ci\.yml$|^\.circleci/|(^|/)Jenkinsfile$|^azure-pipelines\.yml$"
            r"|^\.buildkite/|^\.pre-commit-config\.yaml$|^(Makefile|justfile|Taskfile\.ya?ml|tox\.ini|noxfile\.py)$"
        ),
    ),
    ("scheduled jobs", re.compile(r"(^|/)(dags|schedules?|cron)/|\.cron$", re.IGNORECASE)),
    (
        "deploy and infra",
        re.compile(r"(^|/)Dockerfile[^/]*$|docker-compose[^/]*\.ya?ml$|\.tf$|(^|/)(helm|k8s|terraform|infra)/"),
    ),
    ("sql", re.compile(r"\.sql$", re.IGNORECASE)),
    ("python", re.compile(r"\.py$")),
    ("config and env", re.compile(r"(^|/)\.env[^/]*$|\.(toml|ini|cfg|ya?ml|json)$|(^|/)settings[^/]*$")),
    ("docs", re.compile(r"\.(md|rst|txt)$|(^|/)docs/")),
]


class GitError(RuntimeError):
    pass


class Git:
    """Thin wrapper: every call is `git -C <repo> ...` with stable, unquoted path output."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def run(self, *args: str) -> str:
        cmd = ["git", "-C", str(self.repo), "-c", "core.quotePath=false", *args]
        done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
        if done.returncode != 0:
            raise GitError(f"git {' '.join(args)}: {done.stderr.strip()}")
        return done.stdout

    def show(self, rev: str, path: str) -> str:
        try:
            return self.run("show", f"{rev}:{path}")
        except GitError:
            return ""


@dataclass
class Change:
    status: str  # A, M, D, R (rename keeps the new path)
    path: str
    old_path: str
    surface: str = "other"
    old_lines: set[int] = field(default_factory=set)
    new_lines: set[int] = field(default_factory=set)
    symbols: set[str] = field(default_factory=set)
    removed: set[str] = field(default_factory=set)
    writes: set[str] = field(default_factory=set)
    reads: set[str] = field(default_factory=set)
    added_text: list[str] = field(default_factory=list)
    destructive: bool = False


@dataclass
class Target:
    """One thing whose dependents we look for, and the pattern that finds a reference to it."""

    label: str
    origin: str
    pattern: re.Pattern[str]
    removed: bool = False
    hits: list[str] = field(default_factory=list)


def surface_of(path: str) -> str:
    return next((name for name, rx in SURFACES if rx.search(path)), "other")


def parse_changes(git: Git, base: str) -> list[Change]:
    out = git.run("diff", "--name-status", "-z", "-M", base, "HEAD").split("\0")
    changes, i = [], 0
    while i < len(out) - 1:
        status = out[i][:1]
        if status in "RC":
            changes.append(Change(status, out[i + 2], out[i + 1]))
            i += 3
        else:
            changes.append(Change(status, out[i + 1], out[i + 1]))
            i += 2
    for c in changes:
        c.surface = surface_of(c.path)
    return changes


def attach_line_numbers(git: Git, base: str, changes: list[Change]) -> None:
    by_path = {c.path: c for c in changes}
    current: Change | None = None
    for line in git.run("diff", "-U0", "--no-color", "--no-ext-diff", "-M", base, "HEAD").splitlines():
        if line.startswith("diff --git "):
            current = None
        elif line.startswith("--- a/") and current is None:
            current = next((c for c in changes if c.old_path == line[6:]), None)
        elif line.startswith("+++ b/"):
            current = by_path.get(line[6:], current)
        elif current is not None and (m := HUNK_RE.match(line)):
            a, b, c_, d = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
            current.old_lines.update(range(a, a + b))
            current.new_lines.update(range(c_, c_ + d) if d else [c_])
        elif current is not None and line.startswith("+") and not line.startswith("+++ "):
            current.added_text.append(line[1:])


def top_level_names(source: str, lines: set[int] | None) -> set[str]:
    """Top-level def, class and assigned names in source; only those overlapping lines when given."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    names: set[str] = set()
    for node in tree.body:
        start = min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))])
        end = getattr(node, "end_lineno", None) or node.lineno
        if lines is not None and not any(start <= n <= end for n in lines):
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names.update(t.id for t in targets if isinstance(t, ast.Name))
    return names


def sql_statements(source: str, lines: set[int] | None) -> str:
    """Text of the statements (split on ';') that overlap lines; the whole file when lines is None."""
    picked, line_no = [], 1
    for stmt in source.split(";"):
        span = set(range(line_no, line_no + stmt.count("\n") + 1))
        if lines is None or span & lines:
            picked.append(stmt)
        line_no += stmt.count("\n")
    return ";\n".join(picked)


def sql_tables(sql: str) -> tuple[set[str], set[str], set[str]]:
    """(written tables, read tables incl. dbt sources, dbt refs) in sql. CTE names are not tables."""
    refs = set(REF_RE.findall(sql))
    clean = re.sub(r"\{\{.*?\}\}|\{%.*?%\}", " jinja ", sql, flags=re.DOTALL)
    clean = re.sub(r"--[^\n]*|/\*.*?\*/|'(?:[^']|'')*'", " ", clean, flags=re.DOTALL)
    ctes = {_unquote(n) for n in CTE_RE.findall(clean)}

    def keep(names: list[str]) -> set[str]:
        return {_unquote(n) for n in names} - SQL_NOISE - ctes

    writes = keep(WRITE_RE.findall(clean))
    sources = {f"{schema}.{table}".lower() for schema, table in SOURCE_RE.findall(sql)}
    return writes, (keep(READ_RE.findall(clean)) | sources) - writes, refs


def _unquote(name: str) -> str:
    return name.replace('"', "").replace("`", "").lower()


def module_name(path: str) -> str:
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts and parts[0] in {"src", "lib"}:
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def analyse(git: Git, base: str, c: Change) -> None:
    old = git.show(base, c.old_path) if c.status != "A" else ""
    new = git.show("HEAD", c.path) if c.status != "D" else ""
    if c.path.endswith(".py") and c.surface != "tests":
        before = top_level_names(old, c.old_lines) if old else set()
        after = top_level_names(new, c.new_lines) if new else set()
        c.symbols = {s for s in before | after if s not in STOP_SYMBOLS and len(s) > 2}
        c.removed = c.symbols & (before - top_level_names(new, None))
    elif c.path.lower().endswith(".sql"):
        text = sql_statements(new, c.new_lines) if new else sql_statements(old, None)
        if old and new:
            text += ";\n" + sql_statements(old, c.old_lines)
        c.writes, c.reads, _ = sql_tables(text)
        c.destructive = bool(DESTRUCTIVE_RE.search("\n".join(c.added_text)))


def build_targets(changes: list[Change]) -> list[Target]:
    targets: list[Target] = []
    for c in changes:
        for sym in sorted(c.symbols):
            pat = re.compile(rf"(?<!\w){re.escape(sym)}(?!\w)")
            targets.append(Target(f"`{sym}`", c.path, pat, removed=sym in c.removed))
        if c.path.endswith(".py") and c.surface != "tests" and (mod := module_name(c.path)):
            head, _, tail = mod.rpartition(".")
            alt = rf"|\bfrom\s+{re.escape(head)}\s+import\s+[^\n]*\b{re.escape(tail)}\b" if head else ""
            targets.append(
                Target(
                    f"module `{mod}`",
                    c.path,
                    re.compile(rf"\b(?:import|from)\s+{re.escape(mod)}\b{alt}"),
                    removed=c.status == "D",
                )
            )
        for table in sorted(c.writes):
            parts = table.split(".")
            q = r"[\"`]?\.[\"`]?".join(re.escape(p) for p in parts)
            targets.append(
                Target(f"table `{table}`", c.path, re.compile(rf"(?<![\w.\"`])[\"`]?{q}[\"`]?(?![\w])", re.IGNORECASE))
            )
        if c.path.lower().endswith(".sql") and "models/" in f"/{c.path}":
            stem = PurePosixPath(c.path).stem
            pat = re.compile(rf"""\bref\(\s*(?:['"][\w-]+['"]\s*,\s*)?['"]{re.escape(stem)}['"]""")
            targets.append(Target(f"dbt model `{stem}`", c.path, pat, removed=c.status == "D"))
    return targets


def find_dependents(git: Git, targets: list[Target]) -> None:
    for rel in git.run("ls-files", "-z").split("\0"):
        if not rel:
            continue
        path = git.repo / rel
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\0" in raw[:4096]:
            continue
        text = raw.decode("utf-8", errors="replace")
        for t in targets:
            if rel != t.origin and t.pattern.search(text):
                t.hits.append(rel)


def suggest_risk(changes: list[Change], targets: list[Target], changed: set[str]) -> tuple[str, str]:
    high = [f"migration {c.path}" for c in changes if c.surface == "migrations"]
    high += [f"destructive SQL in {c.path}" for c in changes if c.destructive]
    high += [f"{t.label} removed but still referenced" for t in targets if t.removed and t.hits]
    if high:
        return "High", "; ".join(high)
    medium = [f"writes {', '.join(sorted(c.writes))}" for c in changes if c.writes]
    medium += [
        f"{c.surface}: {c.path}"
        for c in changes
        if c.surface in {"ci", "scheduled jobs", "deploy and infra", "config and env"}
    ]
    outside = sorted({h for t in targets for h in t.hits} - changed)
    if outside:
        medium.append(f"{len(outside)} dependent file(s) outside this diff")
    if medium:
        return "Medium", "; ".join(medium)
    return "Low", "no writes, no migrations, no references outside the diff"


def render(base: str, merge_base: str, head: str, changes: list[Change], targets: list[Target], max_hits: int) -> str:
    changed = {c.path for c in changes}
    out = [
        "## Blast radius",
        "",
        (
            f"Draft from `blast_radius.py`: base `{base}` (merge-base `{merge_base[:10]}`), "
            f"HEAD `{head[:10]}`, {len(changes)} file(s). Text search finds candidates; confirm each before merging."
        ),
        "",
        "**Touches**",
    ]
    for surface in [s for s, _ in SURFACES] + ["other"]:
        group = [c for c in changes if c.surface == surface]
        if not group:
            continue
        out.append(f"- {surface}:")
        for c in group:
            notes = [
                f"symbols: {', '.join(sorted(c.symbols))}" if c.symbols else "",
                f"removed: {', '.join(sorted(c.removed))}" if c.removed else "",
                f"writes: {', '.join(sorted(c.writes))}" if c.writes else "",
                f"reads: {', '.join(sorted(c.reads))}" if c.reads else "",
                "destructive statement" if c.destructive else "",
            ]
            extra = "; ".join(n for n in notes if n)
            out.append(f"  - `{c.path}` ({c.status}){' - ' + extra if extra else ''}")
    out += ["", "**Depends on it**"]
    found = [t for t in targets if t.hits]
    for t in found:
        shown = [f"`{h}`" + (" (in this diff)" if h in changed else "") for h in sorted(t.hits)[:max_hits]]
        more = f", and {len(t.hits) - max_hits} more" if len(t.hits) > max_hits else ""
        flag = " REMOVED," if t.removed else ""
        out.append(f"- {t.label} from `{t.origin}`:{flag} {', '.join(shown)}{more}")
    if not found:
        out.append(
            "- No references found by text search. Check dynamic imports, string-built table names and consumers outside this repo."
        )
    quiet = [t.label for t in targets if not t.hits]
    if quiet and found:
        out.append(f"- No references found for: {', '.join(quiet)}")
    level, reason = suggest_risk(changes, targets, changed)
    writes = sorted({w for c in changes for w in c.writes})
    out += [
        "",
        (
            f"**Data impact**: tables written: {', '.join(writes) if writes else 'none found'}. "
            "<rows or partitions rewritten, reversible or not, backfill needed>"
        ),
        f"**Risk**: {level} (suggested) - {reason}. <confirm or change, with the reason>",
        "**Rollback**: <revert commit / down migration or restore step / flag / deploy order>",
        "**Verified by**: <commands run and their results>",
    ]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draft the Blast radius section of a PR body.")
    parser.add_argument("base", nargs="?", default="origin/main", help="base ref of the PR (default origin/main)")
    parser.add_argument("--repo", default=".", help="path inside the repository (default .)")
    parser.add_argument("--max-hits", type=int, default=15, help="dependents listed per target (default 15)")
    args = parser.parse_args(argv)
    try:
        git = Git(Path(Git(Path(args.repo)).run("rev-parse", "--show-toplevel").strip()))
        merge_base = git.run("merge-base", args.base, "HEAD").strip()
        head = git.run("rev-parse", "HEAD").strip()
        changes = parse_changes(git, merge_base)
        attach_line_numbers(git, merge_base, changes)
        for c in changes:
            analyse(git, merge_base, c)
        targets = build_targets(changes)
        find_dependents(git, targets)
    except (GitError, FileNotFoundError) as error:
        print(f"blast_radius: {error}", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not changes:
        print(f"No changes between {args.base} and HEAD: nothing to assess.")
        return 0
    sys.stdout.write(render(args.base, merge_base, head, changes, targets, args.max_hits))
    return 0


if __name__ == "__main__":
    sys.exit(main())
