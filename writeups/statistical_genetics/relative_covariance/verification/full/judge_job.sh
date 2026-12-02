#!/usr/bin/env bash
#SBATCH --partition=short
#SBATCH --cpus-per-task=1
#SBATCH --mem=32G
#SBATCH --time=2:00:00
#SBATCH --job-name=psgw_full_judge
# Collect, judge and report the full run with the frozen psgs (as one sbatch job).
#   sbatch -o LOG judge_job.sh HERE
# Writes into <root>/judge/: results.jsonl (simmgr export), judged.jsonl (check judge), symbolic.jsonl (pathMgr),
# report/ (index.html, report.md, results.json, reader.json), resource_assessment.tsv, compare_pilot.{txt,json};
# and the dashboard sidecars (report/ copy and panel.json, previous ones kept as .prev).
set -uo pipefail
HERE="${1:?the full/ directory}"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/wfull}"
# Judge/report code: psgs integration 417ef50 (a1aec6a + the judge fix 42a5f1c), frozen beside the run's code; it goes first
# on PYTHONPATH. The run itself used psgs a1aec6a ($CODE/psgs). Set PSGW_JUDGE_CODE=$CODE to judge with the run's own psgs.
JCODE="${PSGW_JUDGE_CODE:-$CODE/psgs_judge}"
RUN="${PSGW_FULL_RUN:-/n/scratch/users/n/nur479/psgw_full/run}"
SIDE="${PSGW_FULL_SIDECARS:-/n/scratch/users/n/nur479/dash_sidecars/full}"
PILOT_JUDGED="${PSGW_PILOT_JUDGED:-/n/scratch/users/n/nur479/psgw_pilot/project/judge/judged.jsonl}"
ROOT=$(grep '^project_root:' "$RUN/configs/light.yaml" | sed 's/^project_root: *//')
OUT="$ROOT/judge"; mkdir -p "$OUT"
module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$JCODE/src:$CODE/psgs/src:$CODE/pathMgr/src:$CODE/falconer:$CODE/simmgr"
set -e
echo "[$(date +%T)] collect and export"; "$HERE/collect_full.sh" --export
cp "$RUN/plan.json" "$RUN/requirements_full.json" "$OUT/"
[ -f "$OUT/judged.jsonl" ] && [ ! -f "$OUT/judged_v1.jsonl" ] && cp "$OUT/judged.jsonl" "$OUT/judged_v1.jsonl"   # keep the first judgment
set +e
echo "[$(date +%T)] judge"
/usr/bin/time -v python -m popstatgensim check judge "$RUN/plan.json" --requirements "$RUN/requirements_full.json" \
  --measurements "$OUT/results.jsonl" -o "$OUT/judged.jsonl" > "$OUT/judge.log" 2> "$OUT/judge.time"
echo "check judge exit status $? (non-zero: some results violated or errors; see judge.log)"
echo "[$(date +%T)] symbolic"
python -m pathmgr check "$RUN/plan.json" -o "$OUT/symbolic.jsonl" > "$OUT/symbolic.log" 2>&1
echo "pathMgr check exit status $?"
SYM=""; [ -s "$OUT/symbolic.jsonl" ] && SYM="$OUT/symbolic.jsonl"
set -e
echo "[$(date +%T)] report"
rm -rf "$OUT/report"
python -m popstatgensim check report "$RUN/plan.json" "$OUT/judged.jsonl" $SYM --macros "$CODE/psgw/tex/macros.sty" \
  -o "$OUT/report" --title "relative_covariance.tex: verification (full run)"
[ -d "$SIDE/report" ] && { rm -rf "$SIDE/report.prev"; mv "$SIDE/report" "$SIDE/report.prev"; }
[ -f "$SIDE/panel.json" ] && cp "$SIDE/panel.json" "$SIDE/panel.json.prev"
cp -r "$OUT/report" "$SIDE/report"; cp "$RUN/plan.json" "$SIDE/report/plan.json"
python -m popstatgensim check panel "$RUN/plan.json" "$OUT/judged.jsonl" $SYM --report-href "$SIDE/report" \
  -o "$SIDE/panel.json" --title "Verification (full run)"
cat > "$SIDE/report/SOURCES.txt" <<EOT
Inputs of reader.json and the report (the full psgw verification run, task-20261202-010134).
plan.json   compiled plan of the psgw verification translation at dc5bbc6 (tex commit 862c66f); run with frozen psgs a1aec6a.
Judge code  frozen psgs integration 417ef50 (a1aec6a + judge fix 42a5f1c, task-20261202-163928), $JCODE.
records     $OUT/judged.jsonl: psgs check judge (psgs 417ef50) of the run's measurement records
            ($OUT/results.jsonl, simmgr v2 4153ae8 export)$( [ -n "$SYM" ] && echo ", plus pathMgr dc500eb's symbolic results")
Built by verification/full/judge_job.sh on $(date +%Y-%m-%d).
EOT
echo "[$(date +%T)] compare with the pilot"
{ echo "NOTE: written by pilot/compare_verdicts.py called as (full, pilot): read 'toy' as the pilot and 'pilot' as the full run."; echo
  python "$HERE/../pilot/compare_verdicts.py" "$OUT/judged.jsonl" "$PILOT_JUDGED" --json "$OUT/compare_pilot.json" 2>&1; } > "$OUT/compare_pilot.txt" || true
python - "$OUT/judged.jsonl" <<'PY'
import json, sys
from collections import Counter
v = Counter(); by = Counter()
for line in open(sys.argv[1]):
    r = json.loads(line); v[r["verdict"]] += 1; by[(r["scenario"] or "-", r["verdict"])] += 1
print("verdicts:", dict(v))
for (s, x), n in sorted(by.items()):
    print(f"  {s}\t{x}\t{n}")
PY
echo "[$(date +%T)] done: $OUT/report, $SIDE/panel.json"
