import argparse
import math
import random
import sys
import tempfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def write_files(directory, rows, rows_per_file):
    paths = []
    for first in range(0, rows, rows_per_file):
        keys = range(first, min(first + rows_per_file, rows))
        path = directory / f"part-{first:09d}.parquet"
        table = pa.table({"order_id": pa.array(keys, type=pa.int64()), "amount_cents": pa.array([3 * k for k in keys])})
        pq.write_table(table, path)
        paths.append(path)
    return paths


def touched_files(paths, changed):
    touched = 0
    for path in paths:
        keys = pq.read_table(path, columns=["order_id"]).column("order_id").to_pylist()
        if not changed.isdisjoint(keys):
            touched += 1
    return touched


def expected_untouched(share, rows_per_file):
    return (1 - share) ** rows_per_file


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=200_000)
    parser.add_argument("--rows-per-file", default="100,700,5000")
    parser.add_argument("--shares", default="0.001,0.01")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)
    print("| rows per file | files | changed share | files rewritten | measured untouched | (1 - share)^rows_per_file |")
    print("|---|---|---|---|---|---|")
    off = []
    with tempfile.TemporaryDirectory() as tmp:
        for rows_per_file in map(int, args.rows_per_file.split(",")):
            directory = Path(tmp) / str(rows_per_file)
            directory.mkdir()
            paths = write_files(directory, args.rows, rows_per_file)
            for share in map(float, args.shares.split(",")):
                changed = set(rng.sample(range(args.rows), round(args.rows * share)))
                touched = touched_files(paths, changed)
                measured = 1 - touched / len(paths)
                expected = expected_untouched(share, rows_per_file)
                tolerance = max(0.02, 4 * math.sqrt(expected * (1 - expected) / len(paths)))
                print(f"| {rows_per_file} | {len(paths)} | {share} | {touched} | {measured:.4f} | {expected:.4f} |")
                if abs(measured - expected) > tolerance:
                    off.append((rows_per_file, share))
    if off:
        print(f"measured untouched fraction outside tolerance for {off}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
