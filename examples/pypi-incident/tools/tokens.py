"""Median input tokens per reading call, from records' usage, per runs folder.
usage: python3 -I tokens.py RUNS_DIR...   (folders under examples/pypi-incident)"""

import json
import pathlib
import statistics
import sys

S = pathlib.Path(__file__).resolve().parent.parent
for name in sys.argv[1:]:
    toks = [
        json.loads(line)["usage"].get("input_tokens", 0)
        for p in (S / name).glob("*/*.jsonl")
        for line in open(p, encoding="utf-8")
        if line.strip() and json.loads(line).get("usage")
    ]
    toks = [t for t in toks if t]
    print(
        f"{name:16} calls {len(toks):4}  "
        f"median input tokens {statistics.median(toks):6.0f}  total {sum(toks):8}"
    )
