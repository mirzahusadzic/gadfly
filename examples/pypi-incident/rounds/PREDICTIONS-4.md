# Round 4: the report's diagram as a line (before any call)

Round 3's cached-501 misses said the lines "do not say the cached response was for a
`.metadata` request"; the report draws it in its diagram "Before infra#245", which my line
rules left out. Pool v2 adds that diagram's text as home-11d, after home-11, in its own words
with its edges as arrows. Nothing else changes: reading v2, maker v1.

### Step 1: the check, 20 questions

Luna at `none`, free text, the reading instruction quoted as the rules, ten times each, on
cached-501 with round 3's run 2 lines (t28-2, home-11, home-12), without home-11d (old) and
with it (new):

"According to the lines alone, which request's bad response was cached and served to every
later request for the same file? Quote the words that decide."

1. New: at least 9 of 10 name the `.metadata` request (with its query string).
2. Old: at most 6 of 10 name it.

If 1 fails, the round does not run, and the line is looked at again.

### Step 2: round 4

The pool changed, so the maker points anew three times; all twelve claims pointed, three
runs (36 frames, about 600 reading calls). Baseline and repeat, of 18, against round 3:

1. cached-501 at least 16 (round 3: 8).
2. The other eleven within 2 of round 3 (noise was 14; the maker is unchanged).
3. At least 34 of 36 runs read as expected.
4. The median reading call at most 20% of the input tokens of one with every line.
5. The maker picks home-11d for cached-501 in at least 2 of 3 pointings.
