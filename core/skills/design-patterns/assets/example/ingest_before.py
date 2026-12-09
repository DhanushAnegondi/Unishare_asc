"""Before the refactor: one function branches on source type, reads global config and retries inline.

Kept as shipped so the characterization tests can pin its behaviour. Do not copy this shape.
"""

import csv
import io
import json
import os
import time
import urllib.error
import urllib.request

CONFIG = {
    "source_type": os.environ.get("SOURCE_TYPE", "csv"),
    "location": os.environ.get("SOURCE_LOCATION", "orders.csv"),
    "output": os.environ.get("OUTPUT_PATH", "orders.jsonl"),
    "max_retries": int(os.environ.get("MAX_RETRIES", "3")),
}


def load_records():
    st = CONFIG["source_type"]
    if st == "csv":
        with open(CONFIG["location"], encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    elif st == "jsonl":
        with open(CONFIG["location"], encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
    elif st == "http":
        attempt = 0
        while True:
            try:
                with urllib.request.urlopen(CONFIG["location"], timeout=10) as resp:
                    rows = json.load(io.TextIOWrapper(resp, encoding="utf-8"))["items"]
                break
            except urllib.error.URLError:
                attempt += 1
                if attempt >= CONFIG["max_retries"]:
                    raise
                time.sleep(2 ** attempt)
    else:
        raise ValueError("unknown source " + st)
    out = []
    for r in rows:
        out.append({"order_id": str(r["id"]), "amount_cents": int(round(float(r["amount"]) * 100)), "source": st})
    return out


def main():
    records = load_records()
    with open(CONFIG["output"], "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    return len(records)


if __name__ == "__main__":
    main()
