# Round 7 and 7b, read back against PREDICTIONS-7.md (50a3f7c2…) and PREDICTIONS-7b.md

### Round 7

h-rollback-2, baseline and repeat: 3 of 18 pointed, 18 of 18 with every line. Runs read as
expected: 0 of 3 pointed, 3 of 3 with every line.

1. At least 16 of 18 both ways: wrong pointed (3), held with every line (18).
2. At least 5 of 6 runs: wrong, 3.
3. Pointings hold t15-1 and t17-1 in at least 2 of 3: held, 3 of 3.
4. Maker cost per call between $0.00035 and $0.0011: held, $0.00068 measured over 51 calls
   (input 185,247 tokens, 69% cached; output 54,884). The estimate was $0.00075.

The pointed misses all read unclear, saying the lines "do not say what prompted the rollback".

### Round 7b

On round 6's run 3 lines exactly, which differ from round 7's run 3 only by sum-2: unclear in
13 of 18, does-not-support in 5.

1. sum-2 tipped it (does-not-support in at least 15): wrong.
2. The reader varies: held. The baseline prompt is byte-identical to round 6's run 3
   (95351d94…), on the same model and route; round 6 read it does-not-support in 5 of 6, this
   round unclear in 13 of 18.

So the corrected answer stands on the report, and the reader reaches it firmly with every
line (36 of 36 across rounds 6 and 7, where the whole timeline is there) but not in a small
frame, where the same prompt reads either way from one hour to the next. The chain rests on
an inference from dates (the rollback came before the reports of what it caused), which a
reader at `none` makes or does not. For the post-mortem: a claim on the reader's edge, which
only repeated readings show; `gadfly stats` and `firm` are the instruments for it.
