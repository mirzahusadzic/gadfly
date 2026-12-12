# Round 2, amended after its check (before any call of the round)

Step 1 of PREDICTIONS-2.md (57fe63ad…): logs 5 of 5 unclear and spike 5 of 5
does-not-support held; recovery with its anchors cut read does-not-support in 4 of 5, against
a prediction of at least 4 unclear. All five of those answers rest on t19-2 (the routing
override removed on August 19) and can-5 (Fastly "has since removed" PSF traffic from the
canary program): the cut body was not silent, so the rule is not at fault, my assumption was.
As PREDICTIONS-2.md says, the round does not run as written.

Counted from round 1's ablation answers, the other cooled claims are carried by lines outside
their anchors too: noise by home-1, home-13, home-14 and vol-7; old-bugs by home-11, home-1
and vol-8; fix-237 by t19-2. The report states each of these answers more than once. Widening
the anchors until the cut moves them would tune the frames to a verdict, so the anchors stay.

Round 2 runs with reading v2 and noise's corrected inversion, nothing else changed: every
line, the nine taught claims, three runs each (486 calls). Of 36:

1. logs at least 34 (round 1: 32).
2. The other eight at least 34.
3. recovery, old-bugs, fix-237 and noise stay cooled in at least 2 of 3 runs each: the
   report carries each answer by more than one line. (Replaces step 2's prediction 3.)
4. noise's input inversion reads does-not-support in at least 8 of 9.
5. At least 26 of 27 runs read as expected.
