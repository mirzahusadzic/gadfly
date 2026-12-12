"""Counts a round with no calls: per claim, readings of the whole claim
(baseline, repeat, shams) with an expected label, of 36; runs read as
expected; unresolved runs. FRAMES holds run1..3/ (pointed) or the frames
themselves (every line, one frame for all runs). usage: count_point.py FRAMES RUNS"""

import json
import pathlib
import sys

from midwife.frame import parse
from midwife.pipeline import judge
from midwife.types import Record

E = pathlib.Path(__file__).resolve().parent.parent
frames, runs = E / sys.argv[1], E / sys.argv[2]
WHOLE = {"baseline", "repeat", "sham-1", "sham-2"}
total = met = unresolved = 0
for claim in sorted(p.name for p in runs.iterdir() if p.is_dir()):
    good, verdicts = 0, []
    for n in (1, 2, 3):
        path = runs / claim / f"{n}.jsonl"
        if not path.exists():
            continue
        fp = frames / f"run{n}" / f"{claim}.json"
        fr = json.loads(
            (fp if fp.exists() else frames / f"{claim}.json").read_text(encoding="utf-8")
        )
        recs = [Record(**json.loads(line)) for line in open(path, encoding="utf-8") if line.strip()]
        exp = fr["expected"]["claim"]
        good += sum(r.observation in exp for r in recs if r.trial in WHOLE)
        f = judge(parse(fr), recs)[0]
        verdicts.append(f.category + ("*" if not f.expected["met"] else ""))
        total += 1
        met += f.expected["met"]
        unresolved += f.category == "unresolved"
    print(f"{claim:18}{good:>4}  " + "  ".join(verdicts))
print(f"runs as expected {met} of {total}, unresolved {unresolved}")
