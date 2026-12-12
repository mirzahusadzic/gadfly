# Round 6, read back against PREDICTIONS-6.md (9172f072…)

Pointed: 9 of 12 runs read as expected, 1 unresolved; every line: 9 of 12. The three misses,
each way, are h-rollback's runs. The median pointed reading call took 402 input tokens, 14%
of one with every line (2,802).

| Claim | pointed b+r | pointed shams | every b+r | every shams |
| --- | --- | --- | --- | --- |
| patch-date | - | - | - | - |
| h-conveyor | 18/18 | 17/18 | 18/18 | 18/18 |
| h-cost | 18/18 | 6/9 | 18/18 | 18/18 |
| h-same-class | 18/18 | 6/6 | 18/18 | 18/18 |
| h-rollback | 1/18 | 9/18 | 0/18 | 0/18 |

1. Pointed, each at least 16: three held at 18; h-rollback wrong, 1.
2. Every line, each at least 16: three held at 18; h-rollback wrong, 0.
3. At least 11 of 12 runs, both ways: wrong, 9 and 9, h-rollback's three.
4. h-same-class's pointing holds t21-1 in at least 2 of 3: held, 3 of 3.
5. Median pointed call at most 25%: held, 14%.

h-rollback's expected answer is wrong, and the fault is mine. I fixed it as unclear because no
line says why the rollback was made. But the report settles it the other way through a chain
I missed: the partial rollback "left the caching configuration … reverted" and the mismatch
"caused that routing layer to return 502s" (can-3, can-4); the problem started on August 15
(t15-1); the reports came after, the first persistent ones on August 17 (t17-1). The rollback
came before the reports of what it caused, so it was not made in response to them:
does-not-support. The reader said so in 17 of 18 pointed readings and 18 of 18 with every
line, one of them: "the first persistent 502 reports were opened on August 17, while the
problem started on August 15".

As a test of the setup, then: three held-out claims read 18 of 18 both ways, and the fourth
read the report better than its expected answer did. The expected answer stays as written,
since changing a held-out answer after its reading is Mirza's call, not mine.
