# PyPI's file hosting errors: the kept rounds

Everything behind [the example page](../../docs/examples/pypi-incident.md) and [its post-mortem](../../docs/examples/pypi-incident-postmortem.md): the report as published, the lines and claims made from it, every frame read, every record kept, and each round's predictions, written and hashed before its first call.

---

### The source

The incident report is "Incident Report: File Hosting Errors", published on the PyPI blog on 8 September 2026 (https://blog.pypi.org/posts/2026-09-08-file-hosting-errors/). Its source is `docs/blog/posts/2026-09-08-file-hosting-errors.md` in the `pypi/warehouse` repository at commit `da14c326b3c02425ba8fc71fe53fe081713f283e`, licensed under the Apache License 2.0; `source/` keeps that file unchanged, the repository's licence, and where both came from.

What this example changed, as the licence asks to be said:

- **Lines.** `database/lines.json` holds the report's prose cut into sentences, each led by its section heading and, in the timeline, its date (`tools/build_lines.py`). Links keep their text; figures and diagrams are left out.
- **One diagram as a line.** Round 4 added the text of the diagram "Before infra#245" as line `home-11d`, in its own words with its edges written as arrows (`database/pool.json`).
- **Nothing else.** Every other line is the report's text verbatim.

---

### What is here

- `database/`: the lines, the pools, the claims with their expected answers and the lines each rests on, the readings, the pointing maker's instructions, and the frame builder (`frames.py`).
- `rounds/`: each round's `PREDICTIONS-*.md` with its `.sha256`, its read-back, the maker's pointings, the questions asked and their answers.
- `frames-*/` and `runs-*/`: every frame read and its records, one folder a round; a pointed round holds one folder a run, `run1/` to `run3/`.
- `tools/`: the scripts that read the rounds and counted them. They call no model, except `run_round.sh`, `probe.py` and `elenchus.py`, which ran the rounds and questions, and `point.py`, the pointing maker, which reads any Gadfly frames with one input each and is meant for reuse (its use is in its docstring and on the example page).

One clause of `rounds/PREDICTIONS-1.md` named an earlier private study and is withheld here, marked where it stood. Its `.sha256` is of the file as published, so every predictions file here checks with `shasum -a 256 -c rounds/*.sha256`; the file as written before the round's first call hashed to `ce9bbc01e2c60a150e3b11d27b467d0f58aa4f0b5373c5e6071054e8181a65ad`.

Before release, Gadfly came to seed a frame's sham draws without its `expected`, so a frame draws as its twin without a prediction does. In 47 records files a sham then cut other lines, and their 186 sham calls were made again with `gadfly run --kept`, which keeps every other record as it was. No category moved, and no baseline was touched, so every read-as-expected count stands.
