"""Builds reader frames for the PyPI showcase: one frame per claim, with every
line of the report, or with only the lines named in a pointing file (a claim's
anchors are always kept). Refuses a folder that is already there; deletes
nothing.

usage:
  python3 -I frames.py [--reading NAME] [--pool NAME] [--claims all|taught|kept]
                       [--only ID,ID] OUT [POINTING.json]"""

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
KEYS = [
    "name",
    "relation",
    "locus",
    "role",
    "grain",
    "purpose",
    "trajectory",
    "crossing",
    "promise",
    "baseline",
    "body",
    "anchors",
    "inputs",
    "observe",
    "interventions",
    "allowed",
    "expected",
    "standing",
    "carriage",
    "battery",
]


def load(reading_name="reading", pool_name="pool"):
    def read(p):
        return json.loads((HERE / p).read_text(encoding="utf-8"))

    lines, frame, claims, reading = (
        read("lines.json"),
        read("frame.json"),
        read("claims.json"),
        read(f"{reading_name}.json"),
    )
    retired = set(reading.get("without", ()))
    pool = [s for s in lines["spans"] if s["id"] not in retired]
    for add in read(f"{pool_name}.json")["added"]:
        at = [s["id"] for s in pool].index(add["after"]) + 1
        pool[at:at] = [add["span"]]
    quote = [reading["quote"]] if reading.get("quote") else []
    observe = {
        "labels": reading["labels"],
        "instruction": " ".join([reading["instruction"], *reading["rules"], *quote]),
    }
    if quote:
        props = {"label": {"type": "string", "enum": reading["labels"]}, "why": {"type": "string"}}
        frame["battery"] = dict(
            frame["battery"],
            output={
                "schema": {
                    "type": "object",
                    "properties": props,
                    "required": ["label", "why"],
                    "additionalProperties": False,
                },
                "label": "/label",
            },
        )
    return pool, frame, observe, claims


def build(pool, shared, observe, claim, chosen=None):
    keep = None if chosen is None else set(chosen) | set(claim["anchors"])
    fields = dict(
        shared,
        name=claim["name"],
        promise=claim["promise"],
        anchors=claim["anchors"],
        inputs=[{"id": "claim", "text": claim["claim"]}],
        observe=observe,
        allowed=claim["allowed"],
        expected={"claim": claim["expected"]},
        interventions={
            "repeat": True,
            "ablation": True,
            "sham": {"draws": 2},
            **({"inputInversion": claim["invert"]} if claim["invert"] else {}),
        },
        body={"spans": [s for s in pool if keep is None or s["id"] in keep]},
    )
    return {k: fields[k] for k in KEYS}


def text(frame):
    return json.dumps(frame, indent=1, ensure_ascii=False) + "\n"


def main(argv):
    reading_name, which, pool_name = "reading", "all", "pool"
    while argv and argv[0].startswith("--"):
        flag, value, argv = argv[0], argv[1], argv[2:]
        if flag == "--reading":
            reading_name = value
        elif flag == "--pool":
            pool_name = value
        elif flag == "--only":
            which = "only:" + value
        elif flag == "--claims":
            which = value
        else:
            sys.exit(f"unknown flag {flag!r}")
    pool, shared, observe, claims = load(reading_name, pool_name)
    out = pathlib.Path(argv[0])
    chosen = (
        json.loads(pathlib.Path(argv[1]).read_text(encoding="utf-8")) if len(argv) > 1 else None
    )
    if out.exists():
        sys.exit(f"already there: {out}")
    out.mkdir(parents=True)
    for claim in claims:
        if which == "taught" and claim["kept back"] or which == "kept" and not claim["kept back"]:
            continue
        if which.startswith("only:") and claim["id"] not in which[5:].split(","):
            continue
        frame = build(pool, shared, observe, claim, chosen.get(claim["id"]) if chosen else None)
        (out / f"{claim['id']}.json").write_text(text(frame), encoding="utf-8")
        print(out / f"{claim['id']}.json")


if __name__ == "__main__":
    main(sys.argv[1:])
