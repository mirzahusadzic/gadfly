# Round 6: four held-out claims on the final setup (before any call)

s3-flat, kept back, shaped maker v2 through its round 4 misses, so it no longer tests whether
the setup was taught or tuned; only patch-date and other-customers never moved anything. Four
claims are written now, their expected answers and the lines they rest on fixed from the
report before this file (database/claims.json, marked "held out": "round 6"): h-conveyor
(does-not-support), h-cost (supports), h-same-class (supports; its "same class" points back
from the August 24 entry to the August 21 one), h-rollback (unclear, no inversion). Nothing
else changes: reading v2, pool v2, maker v3. Each is read pointed (the maker points three
times, for these claims only) and with every line, three runs each (24 frames, about 400
reading calls and 12 maker calls). Baseline and repeat, of 18:

1. Pointed, each at least 16.
2. Every line, each at least 16.
3. At least 11 of 12 runs read as expected, pointed and with every line alike.
4. h-same-class's pointing holds t21-1 in at least 2 of 3.
5. The median pointed reading call at most 25% of the input tokens of one with every line.
