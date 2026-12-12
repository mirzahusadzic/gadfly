"""Cuts PyPI's incident report into lines: one sentence a line, led by its
section heading (and, in the timeline, its date). Links keep their text;
figures, diagrams, the read-more marker and the second footnote (a joke on a
heading) are left out; the first footnote, which qualifies the background's
heading, is kept in it. Writes database/lines.json; refuses one already there.
usage: python3 -I build_lines.py"""

import hashlib
import json
import pathlib
import re
import sys

S = pathlib.Path(__file__).resolve().parent.parent
src = S / "source/2026-09-08-file-hosting-errors.md"
out = S / "database/lines.json"
if out.exists():
    sys.exit(f"already there: {out}")
text = src.read_text(encoding="utf-8")
body = text.split("---\n", 2)[2]
body = body.split("\n[^well]:")[0]
PREFIX = {
    "Executive summary": "sum",
    "Background: How PyPI's file hosting cache works": "bg",
    "Timeline": "t",
    "Contributing factors": "cf",
    "POP goes the canary": "can",
    "Bugs at home": "home",
    "5xx volume over time": "vol",
    "Going forward": "fwd",
    "Thanks": "thx",
}
h2 = h3 = None
para = []
spans = []
counts = {}
in_code = False


def plain(s):
    s = re.sub(r"\[\^\w+\]", "", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = s.replace("_supposed_", "supposed")
    return re.sub(r"\s+", " ", s).strip()


def flush():
    global para
    if not para:
        return
    p = plain(" ".join(para))
    para = []
    if not p:
        return
    if h2 == "Timeline":
        loc, key = f"Timeline, {h3}", "t" + h3.split()[-1]
    elif h2 == "Contributing factors":
        loc, key = f"Contributing factors, {h3}", PREFIX[h3]
    elif h2.startswith("Background"):
        loc, key = (
            "Background: How PyPI's file hosting cache works (or, how it's supposed to work)",
            "bg",
        )
    else:
        loc, key = h2, PREFIX[h2]
    for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z\[`(#\d]|infra#)", p):
        sent = sent.strip()
        if not sent:
            continue
        counts[key] = counts.get(key, 0) + 1
        spans.append({"id": f"{key}-{counts[key]}", "text": f"{loc}: {sent}", "kind": "report"})


for line in body.splitlines():
    if line.startswith("```"):
        flush()
        in_code = not in_code
        continue
    if in_code or line.startswith("<!--") or line.startswith("!["):
        flush()
        continue
    m = re.match(r"(#{2,3}) (.*)", line)
    if m:
        flush()
        title = re.sub(r"\s*\[\^\w+\]", "", m.group(2)).strip()
        if m.group(1) == "##":
            h2, h3 = title, None
        else:
            h3 = title
        continue
    if not line.strip():
        flush()
        continue
    para.append(line)
flush()
out.write_text(
    json.dumps(
        {
            "source": "source/2026-09-08-file-hosting-errors.md",
            "source sha256": hashlib.sha256(src.read_bytes()).hexdigest(),
            "spans": spans,
        },
        indent=1,
        ensure_ascii=False,
    )
    + "\n",
    encoding="utf-8",
)
print(len(spans), "lines")
for s in spans:
    print(f"{s['id']:9} {s['text']}")
