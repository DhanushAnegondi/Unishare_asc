from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

PARSE_TIME_CALLS = {
    "requests", "httpx", "urllib.request.urlopen", "boto3.client", "boto3.resource", "boto3.Session",
    "Variable.get", "Connection.get", "BaseHook.get_connection", "psycopg.connect", "psycopg2.connect",
    "sqlalchemy.create_engine", "snowflake.connector.connect", "datetime.now", "datetime.utcnow",
    "datetime.today", "date.today", "pendulum.now", "pendulum.today", "time.time", "time.sleep", "open",
    "subprocess", "socket",
}
CLOCK_CALLS = {"datetime.now", "datetime.utcnow", "datetime.today", "date.today", "time.time", "pendulum.now",
               "pendulum.today", "timezone.utcnow"}
LOGICAL_NAMES = {"logical_date", "execution_date", "ds", "ds_nodash", "ts", "ts_nodash", "next_ds", "prev_ds"}
TEMPLATE_LOGICAL = re.compile(r"\{\{\s*(" + "|".join(sorted(LOGICAL_NAMES, key=len, reverse=True)) + r")\b")
HEAVY_IMPORTS = {"pandas", "polars", "pyspark", "numpy", "boto3", "sklearn", "torch", "tensorflow", "snowflake"}
INTERVAL_NAMES = {"data_interval_start", "data_interval_end"}
DAG_NAMES = {"dag", "DAG", "airflow.sdk.dag", "airflow.sdk.DAG"}
HELP = """codes:
  DAG001  network, database, secret or clock call at parse time
  DAG002  heavy library imported at module level
  DAG003  DAG without an explicit schedule= or catchup=
  DAG004  cron string or timedelta schedule while tasks read data_interval_*
  DAG005  default_args missing, retries=0, or execution_timeout missing or None
  DAG006  sensor without reschedule or deferrable mode, or without timeout=
  DAG007  task code reading a clock or the logical date instead of the data interval
exit 1 when any finding is reported"""


@dataclass(frozen=True, slots=True)
class Finding:
    path: str
    line: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.code} {self.message}"


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    return ""


def decorator_name(node: ast.expr) -> str:
    return dotted(node.func if isinstance(node, ast.Call) else node)


def is_task(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(decorator_name(d).split(".")[0] in {"task", "asset"} for d in func.decorator_list)


def is_dag(func: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(decorator_name(d) in {"dag", "airflow.sdk.dag"} for d in func.decorator_list)


def parse_time_nodes(body: list[ast.stmt]) -> Iterator[ast.AST]:
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield from (n for d in stmt.decorator_list for n in ast.walk(d))
            if is_dag(stmt):
                yield from parse_time_nodes(stmt.body)
            continue
        if isinstance(stmt, ast.ClassDef):
            yield from (n for d in stmt.decorator_list for n in ast.walk(d))
            continue
        for child in ast.iter_child_nodes(stmt):
            if isinstance(child, ast.stmt):
                yield from parse_time_nodes([child])
            else:
                yield from ast.walk(child)
        yield stmt


def keyword_map(node: ast.expr | None) -> dict[str, ast.expr] | None:
    if isinstance(node, ast.Dict):
        return {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
    if isinstance(node, ast.Call) and dotted(node.func) == "dict":
        return {k.arg: k.value for k in node.keywords if k.arg}
    return None


def is_constant(node: ast.expr | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and node.value == value and type(node.value) is type(value)


def check_source(source: str, path: str = "<dag>") -> list[Finding]:
    tree = ast.parse(source, filename=path)
    findings: list[Finding] = []

    def add(node: ast.AST, code: str, message: str) -> None:
        findings.append(Finding(path, getattr(node, "lineno", 0), code, message))

    reads_interval = any(
        (isinstance(n, ast.Name) and n.id in INTERVAL_NAMES)
        or (isinstance(n, ast.arg) and n.arg in INTERVAL_NAMES)
        or (isinstance(n, ast.Constant) and isinstance(n.value, str) and any(t in n.value for t in INTERVAL_NAMES))
        for n in ast.walk(tree)
    )
    assigned: dict[str, ast.expr] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            assigned.update({t.id: stmt.value for t in stmt.targets if isinstance(t, ast.Name)})
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            assigned[stmt.target.id] = stmt.value

    def resolve(node: ast.expr | None) -> ast.expr | None:
        return assigned.get(node.id, node) if isinstance(node, ast.Name) else node

    for stmt in tree.body:
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in stmt.names] if isinstance(stmt, ast.Import) else [stmt.module or ""]
            for name in names:
                if name.split(".")[0] in HEAVY_IMPORTS:
                    add(stmt, "DAG002", f"module-level import of {name}; import it inside the task")

    for node in parse_time_nodes(tree.body):
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if any(name == c or name.startswith(c + ".") or name.endswith("." + c) for c in PARSE_TIME_CALLS):
                add(node, "DAG001", f"{name}() runs at parse time; move it into a task or a template")

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for match in TEMPLATE_LOGICAL.finditer(node.value):
                add(node, "DAG007", f"{match.group(1)} in a template: take the interval from data_interval_start/end")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(isinstance(d, ast.Name) and d.id == "dag" for d in node.decorator_list):
                add(node, "DAG003", "bare @dag: set schedule= and catchup= explicitly")
            if is_task(node):
                check_task(node, add)
        if not isinstance(node, ast.Call):
            continue
        name = dotted(node.func)
        kwargs = {k.arg: k.value for k in node.keywords if k.arg}
        if name in DAG_NAMES:
            check_dag_call(node, name, kwargs, resolve, reads_interval, add)
        if name.endswith("Sensor"):
            if not (is_constant(kwargs.get("deferrable"), True) or is_constant(kwargs.get("mode"), "reschedule")):
                add(node, "DAG006", f"{name} pokes in a worker slot; set deferrable=True or mode='reschedule'")
            if "timeout" not in kwargs:
                add(node, "DAG006", f"{name} without timeout= waits up to the 7-day default")
    return sorted(findings, key=lambda f: (f.line, f.code, f.message))


def check_dag_call(node, name, kwargs, resolve, reads_interval, add) -> None:
    for required in ("schedule", "catchup"):
        if required not in kwargs:
            add(node, "DAG003", f"{name}(...) without explicit {required}=")
    schedule = resolve(kwargs.get("schedule"))
    bare_cron = isinstance(schedule, ast.Constant) and isinstance(schedule.value, str)
    delta = isinstance(schedule, ast.Call) and dotted(schedule.func).split(".")[-1] == "timedelta"
    if reads_interval and (bare_cron or delta):
        add(node, "DAG004", f"schedule={ast.unparse(schedule)} is a trigger timetable in Airflow 3: "
                            "data_interval_start == data_interval_end; pass a data-interval timetable")
    default_args = resolve(kwargs.get("default_args"))
    if default_args is None:
        add(node, "DAG005", "no default_args: retries default to 0 and tasks have no execution_timeout")
        return
    mapping = keyword_map(default_args)
    if mapping is None:
        return
    missing = {"retries", "execution_timeout"} - set(mapping)
    if missing:
        add(node, "DAG005", f"default_args missing {', '.join(sorted(missing))}")
    if is_constant(mapping.get("retries"), 0):
        add(node, "DAG005", "default_args retries=0")
    if is_constant(mapping.get("execution_timeout"), None):
        add(node, "DAG005", "default_args execution_timeout=None")


def check_task(func: ast.FunctionDef | ast.AsyncFunctionDef, add) -> None:
    for decorator in func.decorator_list:
        if decorator_name(decorator) == "task.sensor":
            kwargs = {k.arg: k.value for k in decorator.keywords if k.arg} if isinstance(decorator, ast.Call) else {}
            if not is_constant(kwargs.get("mode"), "reschedule"):
                add(func, "DAG006", f"{func.name} pokes in a worker slot; set mode='reschedule'")
            if "timeout" not in kwargs:
                add(func, "DAG006", f"{func.name} without timeout= waits up to the 7-day default")
    arguments = func.args.args + func.args.kwonlyargs
    for arg in arguments:
        if arg.arg in LOGICAL_NAMES:
            add(arg, "DAG007", f"{arg.arg} in task code: take the interval from data_interval_start/end")
    for node in (n for stmt in func.body for n in ast.walk(stmt)):
        if isinstance(node, ast.Call) and dotted(node.func) in CLOCK_CALLS:
            add(node, "DAG007", f"{dotted(node.func)}() in task code: take the interval from data_interval_start/end")
        if isinstance(node, ast.Constant) and node.value in LOGICAL_NAMES:
            add(node, "DAG007", f"{node.value} in task code: take the interval from data_interval_start/end")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static checks for Airflow DAG files, without importing Airflow.",
                                     epilog=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+", type=Path)
    findings = [f for p in parser.parse_args(argv).paths for f in check_source(p.read_text(encoding="utf-8-sig"), str(p))]
    for finding in findings:
        print(finding)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
