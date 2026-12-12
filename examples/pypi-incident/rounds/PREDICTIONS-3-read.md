# Round 3, read back against PREDICTIONS-3.md (e78f54fa…)

Pointed: 34 of 36 runs read as expected (the misses cached-501's runs 2 and 3), 5
unresolved. Kept back with every line: 9 of 9. The maker chose 1 to 13 lines a claim, median
7 of 73. The median reading call took 436 input tokens pointed against 2,760 with every line
(16%); the pointed round's reading calls took 250,179 input tokens, round 2's 1,324,413.

The "of 36" counts mislead in pointed frames, so they are split here. A sham cuts free lines
of the anchors' kind and length; in a frame of a few lines there may be none (cached-501 ran
no sham), or the sham cuts half the frame, lines the answer rests on among them (noise's cut
home-13 and home-14, fix-237's home-4 and t18-3). Baseline and repeat show the reading;
shams show the instrument.

| Claim | Every line, baseline and repeat | Pointed, baseline and repeat | Pointed, shams |
| --- | --- | --- | --- |
| spike | 18/18 | 18/18 | 18/18 |
| fallback | 18/18 | 18/18 | 3/3 |
| recovery | 18/18 | 18/18 | 18/18 |
| old-bugs | 18/18 | 18/18 | 6/6 |
| noise | 18/18 | 14/18 | 6/12 |
| cached-501 | 18/18 | 8/18 | 0/0 |
| logs | 18/18 | 18/18 | 18/18 |
| fix-237 | 18/18 | 17/18 | 0/6 |
| metadata-501 | 18/18 | 18/18 | 17/18 |
| patch-date | 18/18 | 18/18 | 18/18 |
| s3-flat | 18/18 | 17/18 | 12/12 |
| other-customers | 18/18 | 18/18 | 18/18 |

1. Pointed, each taught claim at least 34: wrong, as counted with shams; by baseline and
   repeat, seven of nine read 17 or 18 of 18, cached-501 8 and noise 14.
2. Pointed, kept back, patch-date and s3-flat at least 32, other-customers at least 30:
   patch-date 36 and other-customers 36 held; s3-flat 29 of 30 readings that ran, wrong by
   the bar as written.
3. Every line, kept back, at least 30 each: held, 34, 36 and 36.
4. Pointed at least 34 of 36 runs, kept back with every line at least 8 of 9: held, 34 and 9.
5. Median pointed frame at most 15 of 73 lines: held, 7.
6. Pointed median input tokens at most 40% of every line: held, 16%.
7. At least 3 of round 2's twelve cooled runs read carried pointed: held, 4 (old-bugs 3,
   fix-237 1).

What the misses name (quoted, counted):

- **cached-501:** all ten misses say the lines "do not say the cached response was for a
  `.metadata` request". The prose ties the two only through infra#245 (t28-2, home-12); the
  report's diagram draws it ("501 for the 1MiB segment, cached at the edge" then "Every later
  request: 501"), and my line rules left diagrams out. With every line, other lines bridged
  it. Next: the diagram's text as a line, checked with a question first.
- **noise:** the misses say the lines "do not identify that bug as one in our own
  configuration". vol-8's "this bug" is identified by vol-6 (the cliff is infra#241) and t21-1
  (what infra#241 exempted); both are in the pool, and the maker left them out. Next, after
  the line: a maker step for what a chosen line refers back to.
