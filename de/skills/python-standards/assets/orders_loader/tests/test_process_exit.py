from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from orders_loader.run import Exit

ROOT = Path(__file__).resolve().parents[1]


def page(items: list[dict[str, object]], next_cursor: str | None) -> str:
    return json.dumps({"items": items, "next_cursor": next_cursor})


def order(key: str) -> dict[str, object]:
    return {
        "order_id": key,
        "status": "paid",
        "amount": "10.00",
        "updated_at": "2026-11-02T10:00:00+00:00",
        "seq": 1,
        "customer_email": "planted.person@example.com",
    }


def run_process(tmp_path: Path, pages: dict[str, str], *extra: str) -> int:
    folder = tmp_path / "pages"
    folder.mkdir()
    for name, text in pages.items():
        (folder / f"{name}.json").write_text(text, encoding="utf-8")
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "orders_loader",
            "--pages",
            str(folder),
            "--db",
            str(tmp_path / "orders.db"),
            "--checkpoint",
            str(tmp_path / "cp.json"),
            *extra,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env=dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONDONTWRITEBYTECODE="1"),
        check=False,
    )
    return done.returncode


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        ("done", Exit.OK),
        ("partial", Exit.PARTIAL),
        ("contract_broken", Exit.FATAL),
        ("source_unavailable", Exit.RETRY),
    ],
)
def test_the_process_exits_with_the_scheduler_code_of_each_outcome(
    tmp_path: Path, outcome: str, expected: Exit
) -> None:
    pages = {"start": page([order("A")], None)}
    extra: tuple[str, ...] = ()
    if outcome == "partial":
        extra = ("--budget-seconds", "0")
    if outcome == "contract_broken":
        pages = {"start": json.dumps({"items": [order("A")]})}
    if outcome == "source_unavailable":
        pages = {"start": page([order("A")], "gone")}
    assert run_process(tmp_path, pages, *extra) == expected
