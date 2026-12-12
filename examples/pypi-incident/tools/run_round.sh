#!/bin/zsh
# Reads a round: each frame once per run (run n reads FRAMES/run<n>/ if there,
# else FRAMES/ itself), three runs, Luna at none through the unified battery.
# Skips records already there; stops when a run's openings pass three.
# usage: run_round.sh FRAMES_DIR RUNS_DIR   (paths under examples/pypi-incident)
set -u
S=$(cd "$(dirname "$0")/.." && pwd)
F=$S/$1; R=$S/$2
cd "$S/../.."  # the repository root, for its uv environment
mkdir -p $R
for n in 1 2 3; do
  if [[ -d $F/run$n ]]; then D=$F/run$n; else D=$F; fi
  for f in $D/*.json; do
    c=$(basename $f .json); mkdir -p $R/$c; o=$R/$c/$n.jsonl
    [[ -e $o ]] && continue
    uv run gadfly run $f --battery midwife.batteries.unified:Unified --calls auto --output-tokens 4000 --parallel 4 --out $o >> $R/run.log 2>&1
    opened=$(python3 -c "import json;print(sum(1 for l in open('$o') if json.loads(l)['opening']))" 2>/dev/null || echo 99)
    echo "$o openings $opened" >> $R/run.log
    if (( opened > 3 )); then echo "STOP: $o opened $opened" >> $R/run.log; exit 3; fi
  done
done
echo DONE >> $R/run.log
