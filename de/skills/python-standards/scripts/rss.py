from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

READ = (
    "import sys, pandas as pd, psutil\n"
    "pd.read_csv(sys.argv[1], nrows=int(sys.argv[2]), dtype={'order_id': str})\n"
    "m = psutil.Process().memory_info()\n"
    "print(getattr(m, 'peak_wset', m.rss))\n"
)
MB = 2**20


def write_csv(path: Path, rows: int) -> None:
    with path.open("w", encoding="utf-8") as out:
        out.write("order_id,status,amount,updated_at\n")
        for n in range(rows):
            out.write(f"{n:08d},paid,{n % 99991}.25,2026-11-02T10:{n % 60:02d}:00+00:00\n")


def peak_mb(csv: Path, rows: int) -> float:
    done = subprocess.run(
        [sys.executable, "-c", READ, str(csv), str(rows)],
        capture_output=True,
        text=True,
        check=True,
    )
    return int(done.stdout.strip()) / MB


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Peak working set of a pandas read: sample against full.")
    parser.add_argument("--rows", type=int, default=1_000_000)
    parser.add_argument("--percent", type=int, default=1)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as scratch:
        csv = Path(scratch) / "orders.csv"
        write_csv(csv, args.rows)
        sample = peak_mb(csv, args.rows * args.percent // 100)
        full = peak_mb(csv, args.rows)
    print(
        json.dumps(
            {
                "rows": args.rows,
                "sample_mb": round(sample, 1),
                "full_mb": round(full, 1),
                "sample_extrapolated_mb": round(sample * 100 / args.percent, 1),
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
