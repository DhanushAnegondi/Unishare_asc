from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

SHOWN = 5


def numbers(node: object, path: str) -> Iterator[tuple[str, Decimal]]:
    if isinstance(node, dict):
        for key, value in node.items():
            yield from numbers(value, f"{path}.{key}")
    elif isinstance(node, list):
        for value in node:
            yield from numbers(value, path)
    elif isinstance(node, Decimal):
        yield path, node


def drifts(value: Decimal) -> bool:
    return Decimal(repr(float(value))) != value


def feed_files(arguments: list[Path]) -> list[Path]:
    files: list[Path] = []
    for argument in arguments:
        files.extend(sorted(argument.rglob("*.json")) if argument.is_dir() else [argument])
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Count JSON numbers that change when read as a float.")
    parser.add_argument("feed", nargs="+", type=Path, help="JSON files or directories of them")
    args = parser.parse_args(argv)
    total = 0
    changed: list[str] = []
    for file in feed_files(args.feed):
        document = json.loads(file.read_text(encoding="utf-8"), parse_float=Decimal, parse_int=Decimal)
        for path, value in numbers(document, file.name):
            total += 1
            if drifts(value):
                changed.append(f"{path} {value} -> {float(value)!r}")
    print(f"{len(changed)} of {total} numbers change through float")
    for line in changed[:SHOWN]:
        print(line)
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
