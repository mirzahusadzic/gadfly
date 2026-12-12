"""Asks Luna at `none` questions about a claim it read, through the same
router call and data policy as the unified battery: the frame's lines, the
claim, then one question, parted by lines of dashes. Each answer is kept whole.
Refuses an output file that is already there; deletes nothing.

usage (from the repository root): uv run python ELENCHUS.py QUESTIONS.json OUT.jsonl

QUESTIONS.json is a list of {"id", "frame", "ask", "n", "label": bool, "rules": bool}:
with "label", the answer is a label of the frame's and a reason; without, free
text. With "rules", the frame's own reading instruction is quoted as the rules
the claim was answered under."""

import copy
import hashlib
import json
import pathlib
import sys

from midwife.batteries.crossing import UnifiedMaker

QUESTIONS = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
OUT = pathlib.Path(sys.argv[2])
if OUT.exists():
    sys.exit(f"already there: {OUT}")

LINES = (
    "The lines are quoted from PyPI's incident report of 8 September 2026 on its file hosting "
    "errors of August 2026, one sentence a line, each led by the section it comes from. Use only "
    "the lines given."
)
INSTRUCTION = (
    "You are given lines, then a claim, then a question about the claim, parted by lines of "
    "dashes. " + LINES + " Answer the question."
)
FREE = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}

maker = UnifiedMaker()
with OUT.open("x", encoding="utf-8") as out:
    for q in QUESTIONS:
        frame = json.loads(pathlib.Path(q["frame"]).read_text(encoding="utf-8"))
        line = copy.deepcopy(frame["battery"])
        lines = "\n".join(span["text"] for span in frame["body"]["spans"])
        text = f"{lines}\n\n---\n\n{frame['inputs'][0]['text']}\n\n---\n\n{q['ask']}"
        instruction = INSTRUCTION
        if q.get("rules"):
            instruction = (
                INSTRUCTION
                + ' The claim was answered under these rules: "'
                + frame["observe"]["instruction"]
                + '"'
            )
        schema = FREE
        if q.get("label"):
            labels = frame["observe"]["labels"]
            schema = {
                "type": "object",
                "properties": {
                    "label": {"type": "string", "enum": labels},
                    "why": {"type": "string"},
                },
                "required": ["label", "why"],
                "additionalProperties": False,
            }
        asked = {k: v for k, v in line.items() if k != "output"} | {"instruction": instruction}
        maker.check(asked)  # a router token, and a router that takes the data policy
        for n in range(q["n"]):
            made = maker.answer(asked, text, schema, 1000)
            raw, usage, opening, served = made.raw, made.usage, made.opening, made.served
            out.write(
                json.dumps(
                    {
                        "id": q["id"],
                        "n": n,
                        "frame": q["frame"],
                        "prompt": hashlib.sha256(text.encode()).hexdigest(),
                        "ask": q["ask"],
                        "raw": raw,
                        "opening": opening,
                        "usage": usage,
                        "served": served,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
            out.flush()
            print(q["id"], n, opening or raw[:200], flush=True)
