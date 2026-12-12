"""Per claim, readings with an expected label, split by trial kind: baseline
and repeat (the reading) apart from shams (the instrument), for one or more
rounds. usage: python3 -I bytrial.py LABEL=FRAMES:RUNS ...  (under examples/pypi-incident)"""

import collections
import json
import pathlib
import sys

S = pathlib.Path(__file__).resolve().parent.parent
rounds = [(a.split("=")[0], *a.split("=")[1].split(":")) for a in sys.argv[1:]]
claims = [c["id"] for c in json.load(open(S / "database/claims.json", encoding="utf-8"))]


def tally(frames, runs, cid):
    if not (S / runs / cid).is_dir():
        return None
    c = collections.Counter()
    for n in (1, 2, 3):
        fp = S / frames / f"run{n}" / f"{cid}.json"
        exp = json.loads(
            (fp if fp.exists() else S / frames / f"{cid}.json").read_text(encoding="utf-8")
        )["expected"]["claim"]
        path = S / runs / cid / f"{n}.jsonl"
        for line in open(path, encoding="utf-8") if path.exists() else []:
            d = json.loads(line)
            k = (
                "br"
                if d["trial"] in ("baseline", "repeat")
                else "sh"
                if d["trial"].startswith("sham")
                else None
            )
            if k:
                c[(k, d["observation"] in exp)] += 1
    return c


def cell(c, k):
    return "-" if c is None else f"{c[(k, True)]}/{c[(k, True)] + c[(k, False)]}"


print("| Claim | " + " | ".join(f"{label} b+r | {label} shams" for label, *_ in rounds) + " |")
print("| --- |" + " --- | --- |" * len(rounds))
for cid in claims:
    cs = [tally(f, r, cid) for _, f, r in rounds]
    print(f"| {cid} | " + " | ".join(f"{cell(c, 'br')} | {cell(c, 'sh')}" for c in cs) + " |")
