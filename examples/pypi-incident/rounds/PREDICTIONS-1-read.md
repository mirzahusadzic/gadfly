# Round 1, read back against PREDICTIONS-1.md (ce9bbc01…)

Of 36: logs 32, the other eight 36. 26 of 27 runs read as expected, 1 unresolved (logs, run
3); one call opened ("the answer is not JSON"), counted as a miss.

1. old-bugs, cached-501, metadata-501, spike at least 30: held, 36 each.
2. fallback at least 24: held, 36.
3. fix-237 and logs at most 24: wrong, 36 and 32. I underrated the reader on a clear report.
4. Between 18 and 24 of 27 runs: wrong, 26.
5. At most 3 readings hedge on dates in the reader's future: held, 0.

What the records show (counted):

- **Silence read as against.** All four logs misses are does-not-support with reasons that
  say the lines "do not say" or "do not attribute": unclear by the reading's own words, under
  the wrong label. The same habit holds the dns claims' ablations: with their anchors cut,
  recovery, old-bugs and fix-237 still read does-not-support in 9 of 9, now meaning "not
  shown", so the cut cannot move them and the verdict is cooled.
- **My inversion for noise is wrong.** "Some … did not come from a bug" is true alongside
  "Some … came from a bug", so the inverted claim read supports in 9 of 9. It must read
  "None … came from a bug".
- **No hedging on the future.** No why says the events have not happened.

Next: a reading rule for silence, named by the misses' own reasons and checked on the reader
before a round; and the noise inversion corrected. Each touches its own trials.
