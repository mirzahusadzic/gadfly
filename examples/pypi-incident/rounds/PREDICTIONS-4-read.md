# Round 4, read back against PREDICTIONS-4.md (ee1f8ed1…)

### Step 1: the check

1. New, at least 9 of 10 name the `.metadata` request: held, 10 of 10, each quoting the
   diagram's "501 for the 1MiB segment, cached at the edge".
2. Old, at most 6 of 10: held, 0 of 10; each says the lines "do not establish" it.

### Step 2: round 4

34 of 36 runs read as expected (the misses noise's run 1 and s3-flat's run 2), 3
unresolved, no call opened. The median reading call took 415 input tokens, 15% of one with
every line (2,760).

| Claim | r3 b+r | r3 shams | r4 b+r | r4 shams |
| --- | --- | --- | --- | --- |
| spike | 18/18 | 18/18 | 18/18 | 18/18 |
| fallback | 18/18 | 3/3 | 18/18 | 0/0 |
| recovery | 18/18 | 18/18 | 18/18 | 12/12 |
| old-bugs | 18/18 | 6/6 | 18/18 | 12/12 |
| noise | 14/18 | 6/12 | 16/18 | 5/12 |
| cached-501 | 8/18 | 0/0 | 18/18 | 2/9 |
| logs | 18/18 | 18/18 | 18/18 | 18/18 |
| fix-237 | 17/18 | 0/6 | 18/18 | 0/0 |
| metadata-501 | 18/18 | 17/18 | 18/18 | 9/9 |
| patch-date | 18/18 | 18/18 | 18/18 | 18/18 |
| s3-flat | 17/18 | 12/12 | 13/18 | 6/6 |
| other-customers | 18/18 | 18/18 | 18/18 | 17/18 |

1. cached-501 at least 16: held, 18 (round 3: 8).
2. The other eleven within 2 of round 3: wrong for s3-flat, 13 (17); the rest held.
3. At least 34 of 36 runs: held, 34.
4. Median reading call at most 20% of every line: held, 15%.
5. The maker picks home-11d for cached-501 in at least 2 of 3: held, 3 of 3.

s3-flat's fall is the maker's: in two of three pointings it chose vol-1 alone, and all five
misses come from those one-line frames, saying the line "does not establish that this was
because the fallback was not firing", though vol-1 says so itself; the four-line frame, with
home-2 and home-3, read right in every reading. noise's misses still say the lines do not tie
"this bug" to PyPI's configuration; the maker again left out vol-6 and t21-1. Both are a
maker keeping a line and dropping the lines it leans on: what it refers to, and the mechanism
behind a cause it states. Next: one maker step for both.
