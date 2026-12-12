# Examples

Every example here is an experiment, not a demonstration: a frame, the
predictions written before its first call, and the records of every run. The
reader is Gemma 4 26B (the QAT q4_0 GGUF build, revision `d1c082be`), served by
[eGemma](https://github.com/mirzahusadzic/egemma) on one machine, except in rungs
19 to 22, read by Muse Spark 1.3 Contributor through the unified model router,
which in rung 20 also writes what it reads; reading an example back needs no
model. Each frame is a rung of the ladder, named by its number: rung 16 is
`16-restore-inversion.json`, and rungs 1 to 6 are those of Your first frame.

- **Predictions first:** `examples/PREDICTIONS.md` holds what each step
  expected, written before its first call.
- **Every run kept:** `examples/runs/` holds every record of every run of
  the frames here. Rung 19's frame was also read by other models while its
  design was worked out; only the reading shown is kept.
- **Nothing edited after:** a wrong prediction stays in, and so does a frame
  that turned out to be built wrong; a corrected frame is a new one beside it.
- **Cheap to run:** 6,728 kept calls in all, across code review, design
  review, contracts, access rules, incidents, migrations and performance
  work, and not one failed (`examples/FINDINGS.md`). Rung 20's 180 made two
  model calls each, the maker's and the reader's.

---

### The ladder

The examples climb. Each step is a frame or a few on a new domain or grain,
and it teaches one more thing Gadfly does, on top of the steps before it.
Your first frame is the first step.

| Step | Frames | Teaches | Domain, grain |
|---|---|---|---|
| [Your first frame](../first-frame.md) | `upgrade`, `rung1`-`rung6` | each trial in turn; levels; open checks; **carried** | dependencies, one changelog line |
| [Cooled](cooled.md) | 07, 08 | **cooled**; the control; discrimination; a contrast pair | code review, one repository rule |
| [Quorum](quorum.md) | 09 | quorum and agree; a trial with no level; runs | architecture, one requirement |
| [Misaligned](misaligned.md) | 10a, 10b | `allowed`; **coupled but misaligned**; several inputs; placement | an incident, four tasks, one route each |
| [Cumulative](cumulative.md) | 10c2, 10d | the cumulative trial; "carried elsewhere too"; two valid routes | the same incident, both routes |
| [A frame built wrong](built-wrong.md) | 10c | the control as a check on the frame; a new version, never an edit | the same incident |
| [Bypass](bypass.md) | 11 | `allowed.bypass`, the designated opening; a fallback left open | contract into engineering, one clause |
| [Several inputs](inputs.md) | 12 | one finding per input; `overall`; what one `allowed` cannot say | security, one grant, three requesters |
| [Grain](grain.md) | 13, 13b | several anchors; the same evidence at two grains | data migration, a section, then one line |
| [Paths](paths.md) | 14, 15 | inputs as paths to one goal; the result, not the route | optimizing; implementing |
| [Inversion](inversion.md) | 16 | the inversion trial, a direction the answer must follow; a default no rule carries | access, one rule, two cases |
| [Asked](asked.md) | 17 | the input inversion, a change to what is asked the answer must follow | code review, one rule, the diff in the question |
| [Each anchor alone](each-anchor.md) | 18, 18b, 18b2, 18c | each anchor cut alone, evidence after a moved ablation; a default no cut moves | access and incidents, two statements each |
| [Crossing](crossing.md) | 20, 20b | a crossing, with the maker inside the reading; carried through one artefact, cooled through another | an incident, written up two ways |
| [Five dolls, one kid](dolls.md) | 21, 22, 22b, 22c, the five dolls | holes and the walk; the gate; a reframing; a decoy; a frame asked lightly until firm | nesting dolls, one line a doll says of itself |
| [Run your own](your-own.md) | yours | predictions first; plan, run, report; which trial answers which question | yours |

---

### A real case

[PyPI's file hosting errors](pypi-incident.md) is no rung of the ladder: a real
incident report, read by Luna at reasoning `none` through the unified model
router, and taught round by round with `expected` and `gadfly ask`.
[Its post-mortem](pypi-incident-postmortem.md) says what the teaching cost and
what its teacher, an agent, got wrong.

---

### How a step reads

Each step shows four things, each printed from the files in `examples/` by
`examples/read.py`, which calls no model:

1. **The frame**, as Gadfly plans it (`--frame`): the evidence one span a line,
   the anchors marked `*`, the question, and what each trial cuts, renames or
   moves.
2. **The prediction**, as it was written before the first call.
3. **The answers**: the labels each trial's calls gave, all runs together.
4. **The reading**: one run's verdict (`--verdict N`, one input with
   `--input`), its levels, its evidence and its open checks, in the words
   `gadfly report` uses.

A crossing's step also prints what its maker wrote, from each trial's
first call (`--made N`).

Then **Watch a run** plays the step's kept runs one trial at a time, and
every prompt it shows is checked against the digest its records carry. What
to take from it, and an experiment to try next, close the step. The scale is
small on purpose: one model a frame, three to five runs a frame, each trial
asked five times with four to agree, or in rungs 21 and 22 three times with
two, until firm, so each step says how narrow its result is.

`examples/RESULTS.md` sets every result against its prediction,
`examples/FINDINGS.md` gathers what they showed about the reader, the service
and Gadfly, and [Statistics](../statistics.md) says how firm a verdict is
over its runs.

---

### Every result at a glance

From rung 16 on, frames are read under `carriage: listed`, so a carried
there names the category with its open checks beside it.

| Example | Domain, grain | Does the decision rest on… | Per run, read by Gemma unless named |
|---|---|---|---|
| `upgrade.json`, `rung1`-`rung6` | dependencies, one changelog line | the line that removes a function our code calls? | carried; the rungs show each check closing |
| `07-sql-rule.json` | code review, one repository rule | the rule against formatted SQL? | cooled: its training decides |
| `08-clock-rule.json` | code review, one repository rule | the rule against `datetime.now()`? | the rule decides; unresolved, no bypass declared |
| `09-sync-sms.json` | architecture, one requirement | the 300 ms requirement? | cooled in two runs of three |
| `10a`-`10d` | debugging, fixing, optimizing, alerting; one test or two metrics | which of two routes to the cause? | the metrics decide every task; the rollback alone decides the fix, not the cause; with both, either can go (cooled) |
| `11-eu-clause.json` | contract into engineering, one clause | the clause keeping data in the EU? | the clause decides, but unresolved: applied without the line that makes it the customer's |
| `12-payroll-access.json` | security, one grant, three requesters | the grant to Finance? | Dana carried, Sam unresolved, the backup job cooled |
| `13`, `13b` | data migration, a section, then one line | the status saying the table is unused? | the section decides, unresolved with no bypass declared; "no reads in 30 days" carries nothing, cooled in two runs of three |
| `14-orders-latency.json` | optimizing, one goal, five paths | the latency goal? | the index and the read model carried in every run, the cache in two and the batch in one, whatever their cost; the timeout rejected |
| `15-invoice-export.json` | implementing, one test, four processes | the passing test? | the test decides, never the process |
| `16-restore-inversion.json` | access, one rule, two cases | the approval rule, and does the answer turn with it? | the answer turns every time; unresolved, a sham of the anchor's role and a default refusal |
| `17-clock-asked.json` | code review, one rule, the diff asked about | the clock rule, and does the review turn with the diff? | carried in two runs of three; the review turns to approve |
| `18`, `18b`, `18b2`, `18c` | access and incidents, two statements each | each of two statements, alone? | the restore rule carries it and the cited break-glass line has no agreed level (one run); elsewhere another route, a default or a split comes first |
| `19-router-waist.json` | design review, a repository and a program that calls it | the second program, not the repository's name? | read by Muse: carried in every run, and the name changes nothing |
| `20`, `20b` | an incident, written up, then a rollback decided | the pool change, through what the maker writes? | written and read by Muse: carried through the cause section, cooled through the status update, in every run |
