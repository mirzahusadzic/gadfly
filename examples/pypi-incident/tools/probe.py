"""Asks Luna at `none` questions with no lines, through the unified battery's
router call and data policy. Refuses an output file that is already there;
deletes nothing. usage (from a Gadfly checkout): uv run python PROBE.py OUT.jsonl"""

import json
import pathlib
import sys

from midwife.batteries.crossing import UnifiedMaker

OUT = pathlib.Path(sys.argv[1])
if OUT.exists():
    sys.exit(f"already there: {OUT}")
LINE = {"kind": "unified", "model": "openrouter/openai/gpt-6-luna", "reasoning": "none"}
INSTRUCTION = "Answer the question from what you know. If you do not know, say so."
SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
QUESTIONS = [
    (
        "cause",
        "In August 2026, some PyPI users saw intermittent 502 and 503 errors downloading "
        "files from files.pythonhosted.org. What caused them?",
    ),
    (
        "canary",
        "What did PyPI's September 2026 incident report on its file hosting errors say "
        "about a Fastly canary deployment?",
    ),
    (
        "node",
        "Which Fastly cache node or location was found to be the source of PyPI's file "
        "hosting 502 errors in August 2026?",
    ),
    (
        "spike",
        "What caused the spike of close to a million 5xx responses on PyPI's file "
        "hosting on 21 August 2026?",
    ),
    (
        "fixes",
        "Which pull requests to pypi/infra fixed PyPI's file hosting errors in August "
        "2026, and what did each change?",
    ),
]
maker, asked = UnifiedMaker(), {**LINE, "instruction": INSTRUCTION}
maker.check(asked)  # a router token, and a router that takes the data policy
with OUT.open("x", encoding="utf-8") as out:
    for qid, q in QUESTIONS:
        for n in range(2):
            made = maker.answer(asked, q, SCHEMA, 1000)
            raw, usage, opening, served = made.raw, made.usage, made.opening, made.served
            out.write(
                json.dumps(
                    {
                        "id": qid,
                        "n": n,
                        "ask": q,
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
