"""Put page-data.json into the results page template.

Usage: python build_page.py <page-data.json> <out.html>

Exit codes: 0 written, 2 bad arguments or invalid input.
"""

import json
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "template.html"
MARKER = "/*PAGE_DATA*/null"
REQUIRED = ("paper", "steps", "topics", "claims", "tests")


def build(data: dict, template: str) -> str:
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ValueError(f"page data is missing keys: {', '.join(missing)}")
    if template.count(MARKER) != 1:
        raise ValueError("template must contain the data marker exactly once")
    # "</" would end the script block early if a captured log contains "</script>"
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return template.replace(MARKER, payload)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        data = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
        html = build(data, TEMPLATE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        print(f"error: {err}")
        return 2
    Path(argv[1]).write_text(html, encoding="utf-8")
    print(f"wrote {argv[1]} ({len(html)} chars, {len(data['topics'])} topics)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
