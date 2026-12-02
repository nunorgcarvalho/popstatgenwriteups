#!/usr/bin/env bash
# Collect the pilot: update attempts from Slurm and the group logs, export every record, judge it.
# Safe to run while jobs are still running (it only reads and updates the registry).
#   collect_pilot.sh [--fake]
# simmgr: v2 4153ae8 (reads the pilot's schema-3 registry without migration; trusted memory only,
# group rows in the assessment), from PSGW_SIMMGR. Judging stays on the frozen psgs in PSGW_CODE.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/w121001}"
SIMMGR="${PSGW_SIMMGR:-/n/scratch/users/n/nur479/w183301/simmgr}"
ROOT="${PSGW_PILOT_ROOT:-/n/scratch/users/n/nur479/psgw_pilot/project}"
CFGDIR="$HERE/configs"
if [ "${1:-}" = "--fake" ]; then ROOT=/n/scratch/users/n/nur479/psgw_pilot_fake; CFGDIR="$ROOT/configs"; fi
OUT="$ROOT/judge"; mkdir -p "$OUT"
module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$CODE/psgs/src:$CODE/pathMgr/src:$SIMMGR"
for c in light rm_core rm_redraw rm_sweep amrm_core amrm_sweep relrm relrmuk; do
  python -m simmgr.cli collect --project-config "$CFGDIR/$c.yaml"
done
# predicted versus observed time and memory per attempt (verdicts: ok, ram_tight, time_tight, oom, timeout, ...);
# every plan's table is rewritten by this simmgr so all rows have the same columns and rules
python - "$CFGDIR/light.yaml" <<'PY'
import sys
from simmgr.config import configured_path, load_project_config
from simmgr.collect import write_resource_assessment
cfg = load_project_config(sys.argv[1])
for d in sorted(configured_path(cfg, "plans_dir").glob("plan_*")):
    write_resource_assessment(cfg, d.name)
PY
{ head -1 "$ROOT"/plans/plan_001/resource_assessment.tsv; tail -q -n +2 "$ROOT"/plans/plan_*/resource_assessment.tsv; } \
  > "$OUT/resource_assessment.tsv" 2>/dev/null || echo "no resource assessment yet (nothing has finished)"
python -m simmgr.cli export-results --project-config "$CFGDIR/light.yaml" -o "$OUT/results.jsonl"
# judge the pilot's studies only (the set names of the sheets are the study digests)
PLAN="$OUT/plan.json"; REQ="$OUT/requirements_pilot.json"
V="$CODE/psgw/writeups/statistical_genetics/relative_covariance"
[ -f "$PLAN" ] || (cd "$V/verification" && python -m popstatgensim check compile . --tex ../relative_covariance.tex --commit c7496cc -o "$PLAN")
python -m popstatgensim check plan "$PLAN" --profile full -o "$OUT/requirements_full.json"
python - "$HERE" "$OUT" <<'PY'
import json, sys
from pathlib import Path
here, out = Path(sys.argv[1]), Path(sys.argv[2])
keep = set()
for f in (here / "sheets").glob("*.json"):
    keep |= {s["name"] for s in json.loads(f.read_text())["sets"]}
req = json.loads((out / "requirements_full.json").read_text())
req["studies"] = [s for s in req["studies"] if s["digest"] in keep]
(out / "requirements_pilot.json").write_text(json.dumps(req))
print(len(req["studies"]), "pilot studies")
PY
# check judge exits non-zero when a result is violated or an error: record it and go on to the report
rc=0; python -m popstatgensim check judge "$PLAN" --requirements "$REQ" --measurements "$OUT/results.jsonl" \
  -o "$OUT/judged.jsonl" > "$OUT/judge.log" 2>&1 || rc=$?
echo "check judge exit status $rc (non-zero: some results violated or errors; see judge.log)"
python -m popstatgensim check report "$PLAN" "$OUT/judged.jsonl" -o "$OUT/report" --title "relative_covariance verification: full-size pilot"
echo "judged: $OUT/judged.jsonl (log judge.log); report: $OUT/report; assessment: $OUT/resource_assessment.tsv"
