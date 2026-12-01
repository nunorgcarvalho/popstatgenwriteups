#!/usr/bin/env bash
# Plan and submit the pilot, class by class, through simmgr. See README.md.
#
#   run_pilot.sh            submit to Slurm for real (needs the user's go-ahead)
#   run_pilot.sh --fake     the same against a fake sbatch (records calls, runs nothing)
#   run_pilot.sh --plan     plan every class and stop (nothing is submitted; later classes
#                           that share a parent with an earlier one are planned as if it were absent)
#
# Why class by class: simmgr's resource fallbacks are per node kind, and one scenario mixes
# 2-hour and 1-minute measure nodes, so each cost class has its own config (configs/<class>.yaml,
# the same project root) and sheet. A class is planned after the previous one is submitted, so
# a shared parent (the rm base population under the redraw studies) is seen as in flight and the
# new arrays depend on it, instead of being built twice.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/w121001}"
MODE="${1:-real}"
ORDER="light rm_core rm_redraw rm_sweep amrm_core amrm_sweep relrm relrmuk"
declare -A OPTS=( [rm_redraw]="--max-nodes-per-group 35" [amrm_sweep]="--max-nodes-per-group 6" )

module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$CODE/psgs/src:$CODE/pathMgr/src:$CODE/simmgr"
CFGDIR="$HERE/configs"
if [ "$MODE" = "--fake" ]; then   # same configs, another project root (scratch, thrown away)
  ROOT="${PSGW_FAKE_ROOT:-/n/scratch/users/n/nur479/psgw_pilot_fake}"
  CFGDIR="$ROOT/configs"; mkdir -p "$CFGDIR"
  for f in "$HERE"/configs/*.yaml; do
    sed "s#^project_root:.*#project_root: $ROOT#" "$f" > "$CFGDIR/$(basename "$f")"
  done
else
  ROOT=$(grep '^project_root:' "$CFGDIR/light.yaml" | sed 's/^project_root: *//')
fi
if [ "$MODE" = "--fake" ]; then
  export FAKE_SBATCH_DIR="$ROOT/fake_sbatch_calls"
  mkdir -p "$ROOT/bin"; cp "$HERE/fake_sbatch.py" "$ROOT/bin/sbatch"; export PATH="$ROOT/bin:$PATH"
fi
cd "$HERE"
if [ ! -f "$ROOT/project_config.yaml" ]; then
  python -m simmgr.cli init --project-root "$ROOT"
fi
for c in $ORDER; do
  python -m simmgr.cli expand-sheet --project-config "$CFGDIR/$c.yaml" --sheet "$HERE/sheets/$c.json" > "$ROOT/expand_$c.log"
  SID=$(python -c "from simmgr.sheet import load_sheet, sheet_id; print(sheet_id(load_sheet('$HERE/sheets/$c.json')))")
  echo "== $c (sheet $SID)"
  python -m simmgr.cli plan --project-config "$CFGDIR/$c.yaml" --sheet "$SID" --chain ${OPTS[$c]:-}
  [ "$MODE" = "--plan" ] && continue
  python -m simmgr.cli submit --project-config "$CFGDIR/$c.yaml" --plan latest
done
