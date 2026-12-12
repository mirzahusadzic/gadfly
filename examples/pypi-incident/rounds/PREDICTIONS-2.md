# Round 2: a reading rule for silence, and noise's inversion corrected (before any call)

Round 1's logs misses said the lines "do not say" under does-not-support, and the dns claims'
ablations read does-not-support for "not shown". Reading v2 adds one rule: "When the lines say
nothing about a part of the claim, and nothing in them is against it, answer unclear, not
does-not-support." Separately, noise's inversion becomes "None … came from a bug" (round 1's
"Some … did not come from a bug" was true alongside the claim, my error); it touches only
noise's input-inversion trial.

### Step 1: the check, 15 readings

Luna at `none`, label and why, the frame's reading instruction quoted as the rules
(elenchus.py's `label` and `rules`), five times each, on frames built under v2:

1. logs with every line: at least 4 of 5 unclear.
2. recovery with its anchors (t20-1, t28-1) cut, round 1's ablation body: at least 4 of 5
   unclear (round 1: does-not-support 9 of 9).
3. spike with every line: 5 of 5 does-not-support; the rule must not move a claim the lines
   contradict.

If 1, 2 or 3 fails, the round does not run as written: the rule is reworded once and checked
again, or the work stops for Mirza.

### Step 2: round 2

Every line, reading v2, the nine taught claims, three runs each (486 calls). Of 36 (round 1:
logs 32, the rest 36):

1. logs at least 34.
2. The other eight at least 34.
3. recovery, old-bugs and fix-237, cooled in all three runs of round 1, read carried in at
   least 2 of 3 runs each: with their anchors cut, the reader now says unclear.
4. noise's input inversion reads does-not-support in at least 8 of 9.
5. At least 26 of 27 runs read as expected.
