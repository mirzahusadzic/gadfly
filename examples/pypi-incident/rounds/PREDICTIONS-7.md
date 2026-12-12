# Round 7: h-rollback corrected, and the maker's cost measured (before any call)

Mirza: fix what we can, and reason about it in the post-mortem. Two fixes:

- **h-rollback-2** corrects h-rollback's expected answer to does-not-support, as a new claim
  with the same text: the rollback caused the mismatch behind the 502s (can-3, can-4), the
  problem started on August 15 (t15-1), the first persistent reports came on August 17
  (t17-1). Anchored on those four lines; inverted with "was not made in response to". It is
  not a fresh test: the same text read does-not-support in 35 of 36 readings in round 6.
- **The maker's usage** is now kept beside each pointing. Its cost was estimated at $0.117 for
  156 calls ($0.00075 a call, assuming no cached input).

The maker points three full passes (17 claims each, 51 calls); h-rollback-2 is read on those
pointings and with every line, three runs each (6 frames). Reading v2, pool v2, maker v3.

1. h-rollback-2, baseline and repeat, at least 16 of 18 pointed and with every line.
2. At least 5 of its 6 runs read as expected.
3. Its pointings hold t15-1 and t17-1 in at least 2 of 3.
4. The measured maker cost per call lies between $0.00035 and $0.0011 (within half of the
   estimate either way).
