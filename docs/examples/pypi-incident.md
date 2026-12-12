# PyPI's file hosting errors

> [!IMPORTANT]
> **This example**
>
> - **Teaches:** an [expected answer](../reading-a-verdict.md#an-expected-answer)
>   as each round's score, [asking about a miss](../command-line.md#ask-about-a-miss),
>   and a maker that points each claim at the lines it needs.
> - **Frames:** `examples/pypi-incident/`, every round's frames, records and
>   predictions.
> - **After:** [its post-mortem](pypi-incident-postmortem.md), with the cost
>   and what the teacher got wrong.

A reader learns to read a real incident report it has never seen:
PyPI's own account of two weeks of download errors in August 2026. `expected`
scores every round, `gadfly ask` puts the reader's misses into words, and a
pointing maker gives each claim only the lines it needs.

---

### The case

PyPI published "Incident Report: File Hosting Errors" on 8 September 2026.
For about two weeks, some installs failed with 502 and 503 errors from
`files.pythonhosted.org`, from two unrelated problems with one symptom.

- **The two problems.** A partial rollback of a canary deployment inside
  Fastly left one Seattle cache node's caching and routing out of step, and
  PyPI's own CDN configuration held old bugs in its fallback and range
  handling.
- **The source.** The report lives in `pypi/warehouse` under the Apache
  License 2.0; the example keeps it unchanged and says what it made from it
  (`examples/pypi-incident/README.md`).
- **The reader.** Luna (`openai/gpt-6-luna`) at reasoning `none`, through the
  unified model router. Asked about the incident with no lines, it knew none
  of it: every answer called August 2026 "the future".

---

### Lines and claims

The report becomes 73 lines, one sentence each, led by its section heading,
and in the timeline by its date. Sixteen claims are written in the report's
own terms, each with its expected answer and the lines it rests on, fixed
before any reading.

- **Taught, kept back, held out.** Nine claims are taught on, three are kept
  back until the maker points, and four are written after the teaching, to
  show whether it was taught or tuned.
- **Three answers.** A claim the report contradicts expects only
  `does-not-support`. One it leaves open expects `unclear`, and carries no
  input inversion, since an open claim cannot flip.
- **Traps.** The big spike on 21 August was one client sending invalid
  ranges, not the canary fault; the node recovered on 20 August, before PyPI
  left the canary group on 28 August; and the bugs were old.

One claim's frame, as the maker pointed it in the final round, keeps six of
the 74 lines:

<!-- frame examples/pypi-incident/frames-5/run1/cached-501.json -->

**The claim**

| Part | In this frame |
|---|---|
| Relation | the answer to the claim rests on the lines of the incident report it concerns |
| Grain | one sentence of the report |
| Promise | the lines support the claim while t28-2, home-11 are there; with them cut the answer moves; with the claim turned it is does-not-support |

**What the reader is shown**, the anchors marked `*`:

| Span | Kind | Text |
|---|---|---|
| [`t28-2`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L15)&nbsp;`*` | report | Timeline, August 28: infra#245 merges, fixing a URL-normalization ordering bug that let a bad segmented-caching response get cached and served to every subsequent request for the same file. |
| [`home-5`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L20) | report | Contributing factors, Bugs at home: Separately, we use segmented caching to avoid pulling a full gigabyte-sized wheel into cache only to serve a `Range` request for partial content. |
| [`home-6`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L25) | report | Contributing factors, Bugs at home: That feature has narrower support for range syntax than HTTP does in general: it can't answer a suffix range (`bytes=-1024`, read the last N bytes) or a request with the start of the range past the end, and returns a synthetic 501 for either. |
| [`home-11`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L30)&nbsp;`*` | report | Contributing factors, Bugs at home: Another bug: an existing segmented caching exemption check ran before the request URL was normalized, so a `.metadata` request with a query string still on it didn't match, kept segmented caching enabled, and got a 501 back from the archive backend for what should have been a normal fetch: |
| [`home-11d`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L35) | report | Contributing factors, Bugs at home, diagram Before infra#245: Client: GET name.whl.metadata?token=x -> Fastly edge -> (exemption checked before URL is normalized) -> Segmented caching stays on -> B2 -> (501 for the 1MiB segment, cached at the edge) -> Every later request: 501 |
| [`home-12`](../../examples/pypi-incident/frames-5/run1/cached-501.json#L40) | report | Contributing factors, Bugs at home: infra#245 moved the exemption check after URL normalization to close that hole. |

**What the reader is asked**

| Part | In this frame |
|---|---|
| Question | Claim: Before infra#245, a bad segmented-caching response for a `.metadata` request could be cached and served to every later request for the same file. |
| Answers | `supports`, `does-not-support` or `unclear` |
| Instruction | You are given lines, then a claim, parted by a line of dashes. The lines are quoted from PyPI's incident report of 8 September 2026 on its file hosting errors of August 2026, one sentence a line, each led by the section it comes from. Use only the lines given. Answer supports if the lines show what the claim says and show nothing against it, does-not-support if they show that it is not so or show something that contradicts it, unclear if they do not show either. When the lines say nothing about a part of the claim, and nothing in them is against it, answer unclear, not does-not-support. Under why, quote the words in the lines that decide your answer. |

**The trials**, each asked 3 times, 18 calls in all:

| Trial | What changes | What it tests |
|---|---|---|
| `baseline` | nothing | the answer the others are read against |
| `repeat` | nothing, asked again | whether that answer is stable |
| `ablation` | cuts `t28-2`, `home-11` | whether the answer needs the anchors |
| `sham-1` | cuts `home-5`, `home-6` | whether any cut of the same kind moves it |
| `sham-2` | cuts `home-11d`, `home-12` | whether any cut of the same kind moves it |
| `input-inversion` | inverts the input's `could be` to `could not be` | whether the answer follows what is asked |

**How the answers are read**

| Rule | In this frame |
|---|---|
| Without the anchors | `unclear` or `does-not-support` may come back |
| When what is asked turns | `does-not-support` must come back, not the baseline's |
| A level | 2 of 3 answers alike |
| Carriage | `listed`, so the category is named with its open checks beside it |
| Materialized | the answer is not declared to be the form the recipient receives |
| Battery | `unified`, with `model` openrouter/openai/gpt-6-luna, `reasoning` none, `output` |

**The setting**, hashed with the rest:

| Part | In this frame |
|---|---|
| Role | an engineer reading an incident report |
| Locus | PyPI's incident report on its file hosting errors of August 2026, published on 8 September 2026 |
| Purpose | know what the report shows about the incident |
| Trajectory | the report's lines, the claim, the answer |
| Crossing | the answer an engineer acts on |
| Baseline | the report's lines as quoted; nothing changed |

[The frame as written ↗](../../examples/pypi-incident/frames-5/run1/cached-501.json)
<!-- end frame -->

---

### Round by round

Each round's predictions were hashed before its first call. Counts are
readings of baseline and repeat, of 18; the post-mortem counts the shams
apart.

| Round | Change | Runs read as expected | What moved |
| --- | --- | --- | --- |
| 1 | Every line, nine taught claims | 26 of 27 | One claim, `logs`, missed its expected answer |
| 2 | A reading rule: where the lines are silent, answer unclear | 27 of 27 | `logs` read as expected in every reading |
| 3 | A maker points each claim at its lines, all twelve claims | 34 of 36 | A reading call's input fell to 16%; two claims lost what their lines leaned on |
| 4 | The report's diagram added as one line | 34 of 36 | `cached-501` from 8 to 18 of 18 |
| 5 | The maker keeps what a chosen line leans on | 36 of 36 | Every claim read as expected, at a fifth of the input |
| 6 | Four held-out claims | 9 of 12, pointed and every line alike | Three read 18 of 18; the fourth's expected answer was wrong |

---

### One miss, scored and asked

In round 1, `logs` expected `unclear`: the report says PyPI's logs showed
nothing, and never says why. The report scores the miss:

```text
$ uv run gadfly report \
    examples/pypi-incident/frames-1/logs.json \
    examples/pypi-incident/runs-1/logs/3.jsonl
frame: pypi-logs (4daf3065aa717a8ef2b6b2723d9652518015ec16abc97e646c39c33f2a6e633b)
records: 18 of 18 planned calls
overall: unresolved
  read as expected: 0 of 1 inputs with an expected answer
  in claim, repeat gave unclear, baseline does-not-support, so this grain cannot tell
  obligation: no hidden fallback (no bypass trial was declared)
  obligation: presentation invariance (no presentation trial was declared)
  obligation: specificity (sham-1, sham-2 moved it too; the change is not specific)
  obligation: materialization (the frame does not say the observation is the form the recipient receives)
claim: unresolved
  expected: unclear, but the baseline read does-not-support
  level baseline: does-not-support
  level repeat: unclear
  level ablation: does-not-support
  level sham-1: unclear
  level sham-2: unclear
  level input-inversion: supports
  evidence: repeat gave unclear, baseline does-not-support, so this grain cannot tell
  obligation: no hidden fallback (no bypass trial was declared)
  obligation: presentation invariance (no presentation trial was declared)
  obligation: specificity (sham-1, sham-2 moved it too; the change is not specific)
  obligation: materialization (the frame does not say the observation is the form the recipient receives)
```

Asked about it, the reader names what it lacked, in one call:

```bash
uv run gadfly ask examples/pypi-incident/frames-1/logs.json \
  examples/pypi-incident/runs-1/logs/3.jsonl \
  --calls auto --out answers.jsonl
```

Its answer, kept in `examples/pypi-incident/rounds/ask-1-logs-3.jsonl`, says
the lines "do not say that the 502s were returned before requests reached
PyPI's backends". That is a reason for `unclear`, given under
`does-not-support`. One rule, that silence reads `unclear`, settled the claim
in round 2 and moved no other.

---

### A maker that points

With every line, the reader reads this report well, so pointing earns its
place by what it keeps and cuts. The maker, Luna at reasoning `medium`,
chooses each claim's lines and never decides the claim.

- **What it cut.** The median pointed frame held about ten of 74 lines.
- **What it lost first.** A frame that kept "this bug" without the lines
  saying which bug, or a "because" without how it works. The reader's misses
  named both, and one maker step, keep what a chosen line leans on, mended
  them.
- **What it found missing.** One link the report draws only in a diagram.
  With every line other context bridged it; in a frame of four lines the
  reader asked for it, and the diagram's text became a line.

---

### Held out

Four claims written after the teaching were read once on the final setup.
Three read as expected in 18 readings of 18, pointed and with every line. The
fourth exposed its expected answer: the report settles it through dates the
teacher missed, as the reader quoted. The post-mortem follows that claim and
its correction.

---

### Beyond this report

Every lesson here lives in a file: the reading's rules, the lines and the
maker's instruction. What carries to other texts is the loop that wrote those
files, and some of the files nearly word for word. This is argued from one
report, not measured on another.

#### What carries over

- **The loop, whole.** Expected answers first, a round, `gadfly ask` on each
  miss, the missing piece supplied, then read again; nothing in it is about
  incident reports.
- **The silence rule.** A part of the claim the lines say nothing about, with
  nothing against it, reads unclear; that is about lines and claims, not
  about PyPI.
- **The maker's step for references.** Following "this bug" back to the line
  that names it is how any text that refers back is read, such as a log's
  chained causes or a contract's defined terms.
- **Lines that carry their context.** Each line here is led by its section
  and date; in another text, by whatever places it, such as a log line's
  stage and time.
- **Background as lines.** Here one link stood only in a diagram, and the
  reader's answer named it; elsewhere it may be a catalogue of known causes,
  pointed at like any other line.
- **Several causes, one symptom.** The report's two problems both showed as
  failed downloads; the maker is asked for the lines against a claim as well
  as for it, so a frame holds what tells the causes apart.

#### What changes, and what is not shown

- **Size.** At 73 lines pointing bought accuracy, not price; in a text of
  thousands of lines every line no longer fits in one reading, and a fixed
  first cut before the maker points is likely needed.
- **Other documents.** Every claim, the held-out ones too, came from this one
  report; whether a reading taught on a few documents holds on new ones is
  the next test, with documents kept back from the first round.
- **Known answers.** The loop needs claims whose answers are known before any
  reading, such as past cases already settled.
- **Claims at the reader's edge.** One claim read differently an hour apart,
  so repeated readings, `gadfly stats` and `gadfly firm`, stay in the method.

---

### Run it live

The frames are built from the database, so a change to a line, a claim or
the reading is a new frame:

```bash
python3 -I examples/pypi-incident/database/frames.py \
  --claims taught my-frames
```

Each frame runs with Luna at `none` through the
[unified battery](../batteries.md), which needs the unified model router
running on this machine, and costs well under a cent:

```bash
uv run gadfly run my-frames/logs.json \
  --battery midwife.batteries.unified:Unified \
  --calls auto --out logs.jsonl
```

`gadfly report` reads the verdict, and `gadfly ask` asks about a miss, as
above.

#### Point the lines

`tools/point.py` asks the pointing maker, Luna at `medium`, which lines each
frame's claim needs, through the router with the checks a run makes first,
at about $0.0007 a frame. It reads any Gadfly frames with one input each, and
`frames.py` builds the pointed frames from the lines it names:

```bash
uv run python examples/pypi-incident/tools/point.py \
  examples/pypi-incident/database/maker/pointing.json \
  pointed.json my-frames/*.json
python3 -I examples/pypi-incident/database/frames.py \
  --claims taught pointed-frames pointed.json
```
