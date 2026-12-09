from __future__ import annotations

import argparse
import io
import json
import re
import sys
import tokenize
from dataclasses import asdict, dataclass
from pathlib import Path

FLAGS = re.IGNORECASE
COLUMN_EQUALITY = r"\w+\.\w+\s*=\s*\w+\.\w+"
SQL_WORDS = re.compile(r"\b(select|insert|update|delete|where|join|values|merge|on\s+conflict|order\s+by)\b", FLAGS)


@dataclass(frozen=True)
class Mutant:
    id: str
    op: str
    line: int
    before: str
    after: str
    start: int
    end: int

    def apply(self, text: str) -> str:
        return text[: self.start] + self.after + text[self.end :]


def keep_case(word: str, template: str) -> str:
    return word.upper() if template.isupper() else word


def boundary(match: re.Match[str]) -> str:
    return {">=": ">", ">": ">=", "<=": "<", "<": "<="}[match.group(0)]


def direction(match: re.Match[str]) -> str:
    word = match.group(0)
    return keep_case("desc" if word.lower() == "asc" else "asc", word)


def and_or(match: re.Match[str]) -> str | None:
    before = match.string[: match.start()]
    if re.search(r"\bbetween\s+\S+\s+$", before, FLAGS):
        return None
    return keep_case("or", match.group(0))


def drop_join_column(match: re.Match[str]) -> str:
    return ""


def coalesce_default(match: re.Match[str]) -> str:
    default = match.group(2)
    if default.startswith("'"):
        changed = "''" if default != "''" else "'mutant'"
    elif "." in default:
        changed = str(float(default) + 1)
    else:
        changed = str(int(default) + 1)
    return f"{match.group(0)[: match.start(2) - match.start(0)]}{changed})"


def drop_tiebreak(match: re.Match[str]) -> str | None:
    items = [item.strip() for item in match.group(2).split(",")]
    if len(items) < 2:
        return None
    return f"{match.group(1)}{', '.join(items[:-1])}"


def inner_to_left(match: re.Match[str]) -> str | None:
    before = match.string[: match.start()]
    if re.search(r"\b(left|right|full|cross|outer|natural)\s+$", before, FLAGS):
        return None
    return keep_case("left join", match.group(0))


OPERATORS = {
    "boundary": ([re.compile(r"(?<![<>!=\-])(>=|<=|>|<)(?![>=])")], boundary),
    "direction": ([re.compile(r"\b(asc|desc)\b", FLAGS)], direction),
    "and_or": ([re.compile(r"\band\b", FLAGS)], and_or),
    "drop_join_column": (
        [
            re.compile(rf"\s+and\s+{COLUMN_EQUALITY}", FLAGS),
            re.compile(rf"(?<=\bon\s){COLUMN_EQUALITY}\s+and\s+", FLAGS),
        ],
        drop_join_column,
    ),
    "coalesce_default": (
        [re.compile(r"coalesce\(\s*([^,()]+?)\s*,\s*('[^']*'|-?\d+(?:\.\d+)?)\s*\)", FLAGS)],
        coalesce_default,
    ),
    "drop_tiebreak": (
        [re.compile(r"(order\s+by\s+)([^()'\"]*?)(?=\s*[)\"']|\s+limit\b|\s*;|\s*$)", FLAGS)],
        drop_tiebreak,
    ),
    "inner_to_left": ([re.compile(r"\b(?:inner\s+)?join\b", FLAGS)], inner_to_left),
}


def sql_spans(path: Path, text: str) -> list[tuple[int, int]]:
    if path.suffix != ".py":
        return [(0, len(text))]
    offsets = [0]
    for line in text.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    groups: list[list[tuple[int, int]]] = [[]]
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.STRING:
            groups[-1].append((offsets[token.start[0] - 1] + token.start[1], offsets[token.end[0] - 1] + token.end[1]))
        elif token.type != tokenize.NL and groups[-1]:
            groups.append([])
    return [span for group in groups if any(SQL_WORDS.search(text, *span) for span in group) for span in group]


def find_mutants(path: Path, text: str, ops: list[str]) -> list[Mutant]:
    found = []
    for op in ops:
        patterns, replace = OPERATORS[op]
        for pattern, (start, end) in [(p, span) for p in patterns for span in sql_spans(path, text)]:
            for match in pattern.finditer(text, start, end):
                after = replace(match)
                if after is None or after == match.group(0):
                    continue
                line = text.count("\n", 0, match.start()) + 1
                found.append(Mutant(f"{op}-{len(found) + 1}", op, line, match.group(0), after, match.start(), match.end()))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List SQL mutants of a .sql file or of the string literals in a .py file.")
    parser.add_argument("target", type=Path)
    parser.add_argument("--ops", default=",".join(OPERATORS))
    args = parser.parse_args(argv)
    ops = [op for op in args.ops.split(",") if op]
    unknown = sorted(set(ops) - set(OPERATORS))
    if unknown:
        parser.error(f"unknown operators: {', '.join(unknown)}")
    for mutant in find_mutants(args.target, args.target.read_text(encoding="utf-8"), ops):
        row = asdict(mutant)
        del row["start"], row["end"]
        print(json.dumps(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
