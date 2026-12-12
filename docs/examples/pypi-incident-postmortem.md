# Post-mortem: teaching a reader PyPI's incident report

What happened while a reader was taught [PyPI's file hosting errors](pypi-incident.md), told in the sections PyPI's own report uses. The incident here is the teacher's: the teacher was an agent, and each place it went wrong is set beside the check that caught it, since Gadfly's readers are mostly agents and these are the mistakes the next one will make.

---

### Executive summary

A reader, Luna at reasoning `none`, learned to read a real incident report it had never seen, for $0.43 at list price. Three pieces of teaching, each named by the reader's own misses, brought every claim to read as expected in 36 runs of 36. Of four claims written afterwards, three read right at once, and the fourth showed that its expected answer was wrong.

---

### Background

The report is PyPI's own, published on 8 September 2026, about two weeks of failed downloads; the reader knew none of it. The teacher wrote 73 lines from it, and claims with their expected answers fixed before any reading.

- **`expected`** scores each round: whether each claim's baseline read the label the frame names for it.
- **`gadfly ask`** asks the reader, once a miss, which words decide what it read and what the lines would need.
- **The pointing maker** chooses each claim's lines without deciding the claim.

---

### Timeline

| Round | Change | Runs read as expected |
| --- | --- | --- |
| 0 | The reader asked about the incident with no lines | It knew none of it, 0 answers of 10 |
| 1 | Every line, nine taught claims | 26 of 27 |
| 2 | One reading rule: silence reads unclear | 27 of 27 |
| 3 | The maker points | 34 of 36 |
| 4 | The report's diagram added as a line | 34 of 36 |
| 5 | The maker keeps what a chosen line leans on | 36 of 36 |
| 6 | Four held-out claims | 9 of 12 |
| 7 | The wrong expected answer corrected, as a new claim | 3 of 3 with every line, 0 of 3 pointed |

Each round's predictions were hashed before its first call, and every frame and record is kept in `examples/pypi-incident/`.

---

### Contributing factors: the teacher's

- **An inversion that did not flip.** "Some … did not come from a bug" is true beside "Some … came from a bug", so the reader rightly read the turned claim as supported. "X because Y" turned into "X although Y" drops the link instead of turning it. A claim the report leaves open cannot flip at all, and Gadfly's rules read its turned twin as misaligned. Rule: an inversion must give the opposite answer, and an open claim carries none.
- **Anchors that missed a second route.** The report says most answers more than once. Cutting the named lines left the answer standing, and the verdict read cooled. Counting which lines carried each answer showed the other routes; the anchors stayed as they were. Rule: cooled is the true verdict for a source that repeats itself, and widening anchors until the cut moves is tuning.
- **An expected answer that was wrong.** A held-out claim, that a rollback was made in response to the error reports, was fixed as open. The report settles it through dates: the rollback came before the reports of what it caused. The reader quoted those dates in 35 readings of 36. Rule: a held-out answer is corrected as a new claim, never edited after its reading.
- **A question that offered a false choice.** Checks before a round asked the reader one question about each new rule, line or maker step. Two of them failed and stopped rounds that would have run on a wrong assumption. Rule: ask with no either-or, and with the reading rules quoted.

---

### Contributing factors: the instrument's

- **Shams in small frames.** A sham cuts free lines of the anchors' kind and length. In a pointed frame of a few lines there may be none, or the sham cuts half the frame, lines the answer rests on among them. The verdict then reads unresolved for a reason the reading did not cause, so the example counts baseline and repeat apart from shams.
- **A claim on the reader's edge.** The corrected claim reads 18 of 18 with every line, where the whole timeline is there. In a small frame, the same prompt, byte for byte, read `does-not-support` in 5 of 6 readings one hour and `unclear` in 13 of 18 the next. Only repeated readings show such a claim; `gadfly stats` and `gadfly firm` measure it.
- **A prediction that changed a draw.** A review before release found that adding `expected` changed a frame's hash, and with it the lines a sham cut when lengths tie. Gadfly now draws from the hash taken without `expected`. In 47 of this example's records files a sham then cut other lines, and their 186 sham calls were made again with `gadfly run --kept`; no verdict moved, and no baseline was touched.

---

### Price

All calls went to Luna through the unified model router, at its list price of $0.10 per million input tokens, $0.01 cached, and $0.50 per million output.

| Part | Calls | Cost |
| --- | --- | --- |
| Readings | 3,411 | $0.284 |
| The pointing maker | 207 | $0.140, at $0.00068 a call measured over 51 calls |
| Questions to the reader | 46 | $0.004 |
| All | 3,664 | $0.43 |

Pointing cut the median reading call from 2,760 input tokens to 540, but not its cost: about $0.00009 a call either way. With every line, 91% of each prompt is the same opening, served from the provider's cache; pointed prompts are short and differ, and 8% of them was cached. On a report this size, pointing pays in what a reader can follow, not in price.

---

### Going forward

For an agent teaching a reader with Gadfly:

1. Write claims in the source's own terms, with expected answers fixed before any reading.
2. Read every line first, then ask about each miss with `gadfly ask`; the answer is a hint for the next frame, never evidence.
3. Supply what the reader names as a new frame, check it with one question first, and keep it only if `expected` moves.
4. Point once every line reads well, and keep what each chosen line leans on.
5. Write fresh claims after the teaching, and read them once, to tell taught from tuned.
