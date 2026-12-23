# Reading a verdict

`judge(frame, records)` returns one `Finding` per input. `overall(findings)`
returns one `Overall` for the frame's test domain. Categories are read by fixed
rules, not by a model.

---

<!-- copy README.md:verdicts -->
### What Gadfly says

Each input gets one **finding**, and a frame with several inputs gets one
**overall** category over them. The categories are not scores; the first rule
that matches names the category.

- **`carried`:** ablation moved the observation as the promise allows, and
  every carriage check passed: presentation and the shams held, the bypass
  exposed its opening, and the frame says the observation is what the
  recipient receives.
- **`coupled but misaligned`:** the observation moves, but not as promised:
  presentation or placement moved it, ablation moved it where the promise
  disallows, or an inversion did not turn it as declared.
- **`cooled`:** ablation left the observation unchanged while a control
  showed the scorer can move, so this relation has no operative influence
  here.
- **`unresolved`:** there is not enough agreed evidence: a trial is missing
  or split, repeat is unstable, a sham moved too, the scorer cannot tell, or a
  check the category needs is still open.
- **`outside scope`:** the receiving owner declares the distinction
  unnecessary, and their own check of that exclusion is recorded.

Every finding keeps its **evidence** (why this category) apart from its
**obligations** (what the trials did not settle), and an obligation is not a
passed check.

Under the default `carriage: all-checks`, a category waits
for the checks it needs: carried for every carriage check, cooled for a
control that moved, outside scope for the owner's scope check. Until then
the finding is unresolved, and any other open check is listed beside the
category. A frame with `carriage: listed` names the category at once and
lists its open checks beside it.
<!-- end copy -->

---

### The rules, in order

For each input, a trial's observations reduce to one level when exactly one
label has at least `agree` of them. The first rule that matches names the
category:

1. **unresolved:** a planned trial has no agreed level, except a one-anchor
   trial, which is evidence only. With `stable`, the baseline and repeat
   sessions must not split, and a call among them that came back as an
   opening splits them, as that session gave no answer. A repeat level that
   differs from the baseline is unresolved too: the grain cannot tell the
   levels apart.
2. **coupled but misaligned:** presentation moved the observation, or
   placement did.
3. **coupled but misaligned:** ablation moved it outside `allowed`, or, for
   ordered labels, in the wrong direction.
4. **cooled:** ablation left it unchanged. If a declared control also left it
   unchanged, the finding is unresolved because the scorer cannot tell; with
   no control, discrimination is open.
5. **unresolved:** a sham moved too, so the change is not specific.
6. **coupled but misaligned:** a declared inversion left it at the baseline,
   or moved it outside `allowed.inversion`: the answer rests on the relation
   but does not follow its sense. An input inversion reads the same against
   `allowed.inputInversion`, on each input its map turns.
7. **carried:** otherwise.

#### Open checks

Whatever the category, the checks still open are listed after it: no hidden
fallback, presentation invariance, specificity, monotonicity and
materialization, direction when an inversion or input inversion is declared,
and discrimination for cooled.

Monotonicity is open when the control, or the cumulative trial, removes the
anchors and more, yet left the level where the ablation moved it from:
cutting more moved it less, so the ablation's move may be the scorer's
spread. Of the kept examples, the approved restore raises it, in every run
of [Inversion](examples/inversion.md) and in two of rung 18c's three: with
every statement cut, Gemma answers Yes from the case alone. So does one of
rung 22b's five runs, whose control answered unknown, as its baseline did.

- **Under the default `carriage: all-checks`:** a category is named only when
  the checks it needs have passed, every carriage check for carried and a
  control that moved for cooled. Otherwise the finding is unresolved, and its
  evidence says why (`not carried while 1 carriage check is open`).
- **Under `carriage: listed`:** the category stands, with its open checks
  listed beside it.

**Carried is about the line, not its sense.** A reader that only matches words
in the line and in what makes it apply can read carried with nothing listed
open, since its answer does rest on them. Only a declared
[inversion](interventions.md#inversion-asks-for-a-direction) asks whether the
answer follows what the line says.

#### Outside scope

`outside scope` comes first when the frame declares `outsideScope`, because
the trials do not test an exclusion; only the owner's check of it is open or
settled. With `scopeCheck`, the finding is outside scope and says who checked
it, from what and when. Without it the finding is unresolved, or outside scope
with the check open under `listed`, and the records are checked either way.

---

### Evidence is not obligation

A finding keeps why its category was named apart from what is still open:

```python
[finding] = judge(frame, kept)
print(finding.category)
print(finding.levels)
print(finding.evidence)
print(finding.obligations)
```

- **`category`:** the fixed-rule answer for this input.
- **`levels`:** each planned trial's agreed level, or `None`.
- **`evidence`:** why this category, such as
  `ablation moved it decline -> grant`.
- **`obligations`:** what did not run or did not pass, such as
  `no hidden fallback (bypass left it at decline)`.

With `eachAnchor`, once the ablation is read, the evidence ends with how the
anchors carry it, read from each one cut alone: `each anchor carries it`,
`the anchors carry it independently; either suffices`, or `s1 carries it; s2
adds nothing alone`. A split baseline or a moved presentation is read first,
and then no such line is said. These lines never change the category
([Interventions](interventions.md) lists them all).

A UI must not merge the two lists, or show an obligation as a warning on an
otherwise unconditional success. Of the essay's five carriage checks, required
influence is the ablation rule, and presentation invariance, no hidden
fallback and materialization stay open until their trials or the frame settle
them. Traceability rests on the records, each of which names its frame,
battery, body, prompt and what served it.

A record keeps its prompt as a SHA-256, not as text. To see what a reader
was given, rebuild each prompt from the frame; its `digest` is the record's
`prompt`:

```python
import json

from midwife.frame import digest, load
from midwife.pipeline import plan, prompt

frame = load("frame.json")
trials = {trial.id: trial for trial in plan(frame)}
inputs = {x["id"]: x for x in frame.inputs}
for record in map(json.loads, open("run.jsonl", encoding="utf-8")):
    trial = trials[record["trial"]]
    text = prompt(frame, trial, inputs[record["input"]])
    assert digest(text) == record["prompt"]
```

The battery adds the frame's instruction and labels to that text. Through a
branch the reader is also given the step first, which its record names by
its SHA-256 and keeps as far as it fits.

---

### An expected answer

A frame may say, under `expected`, which labels each input's baseline may
read, such as a control whose answer is known before the first call. The
frame's hash names it, so it cannot be set after the answers are seen, and it
never changes a category: it is read beside one. Nor does it change a draw:
a sham's tie-break and the resampling of `stats` and `firm` start from the
hash taken without it, so a frame plans the same trials with it or without.

```json
"expected": {"no-receipt": ["decline"]}
```

- **What `report` says:** under the overall category, `read as expected: 1
  of 1 inputs with an expected answer`; under each input named, `expected: decline, and the baseline
  read it`, or `expected: grant, but the baseline read decline`, or `but the
  baseline settled on no label`.
- **What a caller reads:** each finding's `expected`, `{"labels": ["decline"],
  "met": true}`, and the overall verdict's `expected`, `{"no-receipt": true}`;
  a frame without the key has neither, and reads as it did.
- **Across frames:** `firm` says it under its last line, and `portfolio`
  counts the frames whose baselines all read their labels, then names each
  other frame with the inputs that did not.
- **What it adds:** a carried verdict says the answer rests on its evidence,
  not that the answer is the one wanted. Where the answer is known, as for a
  control or a source that should support a sentence, carried and as expected
  together is the reading a caller wanted, with no rule of its own.

#### Asking about a miss

Where a baseline missed its expected labels, [`gadfly ask`](command-line.md#ask-about-a-miss)
asks the frame's own model once which words in the lines decide what it read,
and what they would need where they do not settle it. The answer is a hint for
the next frame: supply what it names as a new frame, and keep it only if
`expected` moves when that frame is run.

- **It never judges.** The answers go to a file of their own; no rule,
  report or count reads them.
- **It counts first.** Each miss is one call, counted before any is made, under
  the frame's own model and data policy.

---

### An answer at the designated opening

`allowed.bypass` names what a reader may say once the connection is cut. Where
it names one label alone, such as `unclear`, that is the frame's [designated
opening](glossary.md#the-frame). Where an answer is not carried and stayed at
that label, the reader found something missing with nothing cut, and the
report says so.

- **What `report` says:** under the input, `designated opening: unclear, and
  the answer stayed there`. `firm` says it under its last line.
- **What a caller reads:** the finding's `designatedOpening`, such as
  `"unclear"`, and `designated_opening` in Python. A finding that did not stay
  there has no such key.
- **When it is said:** every trial has a level, no session split under
  `stable`, and the baseline, the repeat, the presentation, the placement and
  every sham read that label. Where the bypass allows several labels, none is
  named, since one of them may be a real answer.
- **What to do with it:** ask a person what is missing, and add the reply to a
  new frame as evidence of its own.
- **What it is not:** a category, which it never changes, nor the `opening` of
  a record, which says why a call gave no label.

---

### Several inputs

`overall` keeps each input's category and evidence, and names one category for
the frame:

- `outside scope` when declared for the frame;
- otherwise `coupled but misaligned` if any input is;
- otherwise `unresolved` if any input is unresolved, or if carried and cooled
  are mixed;
- otherwise the one category all inputs share.

Shared obligations appear once, and others keep their input's id. The overall
category never makes a weaker input disappear.

---

### Partial and stopped runs

A stopped run is not a verdict on all the planned trials. Continue it with the
records you kept:

```python
continued = run(frame, battery, Budget(calls=12), kept=kept)
all_records = [*kept, *continued.records]
```

The same `(input, trial, run)` is never made twice. A lost record makes its
call missing, and the finding stays unresolved until the call is made again
or deliberately dropped from `kept`. Records from another frame or battery, an
unknown trial, a duplicate run, or a label outside `observe.labels` are
refused.

A run made with `settle` skips the calls a trial no longer needed: four alike
of five, with four to agree, fix its level whatever the fifth would say. Such
a trial reads exactly as it would with every call, and `gadfly report` counts
the calls missing from settled trials (`8 calls missing, none able to change
a level`), whatever left them missing. Any trial a stopped run left short has
a level only once its missing calls could not change it, and under `stable`
the baseline and repeat need every call.

A run made with `--stop-unresolved` asks the trials that most often fix a
verdict first, then asks an input nothing more once every answer its other
trials could give reads unresolved. The finding reads that category with the
evidence and open checks all those answers share, and its last line names
the trials left (`not asked (sham-1, sham-2, bypass); whatever they gave, it
reads unresolved`).

It never stops at another category: a trial not asked could still split, and
a split reads unresolved. Any run whose missing trials could change nothing
reads the same way, so a stopped run and a whole run name one category.

---

### Refused records

Each refusal says what went wrong with a kept record, before any verdict is
read from it.

| Refusal | Meaning |
|---|---|
| `a record is a JSON object` | a stored row is not a record at all |
| `a record lacks keys '...'` | the stored row is not a whole record; it is refused before its call is skipped |
| `a record's ... is not a str` | a field holds the wrong kind of value; the row was written by something else |
| `a record's usage counts are not whole numbers` | `run` keeps usage as whole counts by name; something else wrote this row |
| `a record holds both a label and an opening, or neither` | a call ends in exactly one of the two |
| `a record belongs to another frame` | any frame coordinate changed; the record's hash no longer names this frame |
| `a record was made by battery 'x', not 'y', which the frame names` | a frame is read only by the battery its hash names |
| `a record names input 'x' and trial 'y', which the plan does not have` | the plan or input id changed |
| `a record of trial 'x' was made on another body` | the trial's body hash does not match the current plan |
| `run N is outside the quorum of M` | re-situate with the intended standing; do not edit the record |
| `two records for input 'x', trial 'y', run N` | the persisted set contains the same call twice |
| `... is not one of this frame's labels` | the scorer's answer was outside the declared observation map |
| `a kept record of trial 'x' was made from another prompt` | only when resuming a run: the kept record's prompt digest is not the one this frame plans for that call |
