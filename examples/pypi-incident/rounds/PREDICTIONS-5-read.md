# Round 5, read back against PREDICTIONS-5.md (9b7f7689…) and PREDICTIONS-5b.md (d1bdc1f0…)

### Step 1: the check, in the pointings

With maker v2: s3-flat held home-2 or home-3 in 3 of 3, held; noise held vol-6 or t21-1 in 0
of 3, wrong, so no reading ran. Maker v3 said where a referent is found; its pointings: noise
2 of 3 (vol-5 to vol-7 and t21-1 in run 1, t21-1 in run 2, none in run 3), s3-flat 3 of 3.
Both held, and the round read v3's pointings.

### Step 2: round 5

36 of 36 runs read as expected, 2 unresolved (fix-237, from shams), no call opened. The median
pointed frame held 10 of 74 lines; the median reading call took 540 input tokens, 20% of one
with every line (2,760).

| Claim | r4 b+r | r4 shams | r5 b+r | r5 shams |
| --- | --- | --- | --- | --- |
| spike | 18/18 | 18/18 | 18/18 | 18/18 |
| fallback | 18/18 | 0/0 | 18/18 | 3/3 |
| recovery | 18/18 | 12/12 | 18/18 | 18/18 |
| old-bugs | 18/18 | 12/12 | 18/18 | 18/18 |
| noise | 16/18 | 5/12 | 18/18 | 18/18 |
| cached-501 | 18/18 | 2/9 | 18/18 | 8/12 |
| logs | 18/18 | 18/18 | 18/18 | 18/18 |
| fix-237 | 18/18 | 0/0 | 17/18 | 6/12 |
| metadata-501 | 18/18 | 9/9 | 18/18 | 12/12 |
| patch-date | 18/18 | 18/18 | 18/18 | 18/18 |
| s3-flat | 13/18 | 6/6 | 18/18 | 18/18 |
| other-customers | 18/18 | 17/18 | 18/18 | 18/18 |
| h-conveyor | - | - | - | - |
| h-cost | - | - | - | - |
| h-same-class | - | - | - | - |
| h-rollback | - | - | - | - |

1. noise at least 17: held, 18.
2. s3-flat at least 17: held, 18.
3. The other ten within 2 of round 4: held (fix-237 17, the rest 18).
4. At least 35 of 36 runs: held, 36.
5. Median frame at most 15 lines, median call at most 25%: held, 10 and 20%.

noise read 18 even in run 3, whose pointing held none of the referent lines: its misses were
in the earlier rounds' frames, which also lacked home-5 to home-7; v3's broader pointings
kept those. The step helped through more than the line it named, and that is argued, not
counted.
