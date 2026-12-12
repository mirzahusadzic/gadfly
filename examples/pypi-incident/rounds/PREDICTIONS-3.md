# Round 3, stage 2: the pointing maker, all twelve claims (before any call)

Reading v2, unchanged. Claims expected unclear (logs, other-customers) carry no input
inversion (round 2c). The maker is Luna at `medium` with maker/pointing.json (what, cause,
time, against), never shown an answer; it points three times, once per run, and each claim's
anchors are kept whatever it picks. Every claim is read pointed, three runs (36 frames); the
three kept-back claims are also read with every line, three runs, for comparison (9 frames).
About 36 maker calls and 762 reading calls. Counts are of 36, readings of the whole claim.

1. Pointed, each taught claim at least 34 (round 2: 36 each with every line).
2. Pointed, the kept-back claims: patch-date and s3-flat at least 32 each, other-customers at
   least 30.
3. Every line, the kept-back claims: at least 30 each.
4. Pointed, at least 34 of 36 runs read as expected; every line, kept back, at least 8 of 9.
5. The maker cuts the report: the median pointed frame holds at most 15 of 73 lines.
6. The median reading call of a pointed frame takes at most 40% of the input tokens of a
   reading call with every line (counted from the records' usage).
7. Of the twelve cooled runs of noise, old-bugs, fix-237 and recovery in round 2, at least 3
   read carried pointed, where the maker leaves out lines that said the answer a second time.
