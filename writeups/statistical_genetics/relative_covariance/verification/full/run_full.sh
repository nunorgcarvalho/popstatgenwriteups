#!/usr/bin/env bash
# Register, plan and submit the full run, class by class, through simmgr (frozen v2). See README.md.
#
#   run_full.sh --fake       the whole scheme against a fake sbatch in a throw-away root (records calls, runs nothing)
#   run_full.sh --register   init the real project root and register the sheets (expand-sheet); plans and submits nothing
#   run_full.sh --submit     plan and submit every class for real (needs the coordinator's go)
#
# A class is planned after the previous one is submitted, so a parent shared with an earlier class (the rm base
# populations under the redraw studies) is seen as in flight and the new arrays wait on it (--dependency=afterany).
# Inside a class, --chain submits every wave together. Group sizes come from each config's resources.max_nodes_per_group.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/wfull}"
RUN="${PSGW_FULL_RUN:-/n/scratch/users/n/nur479/psgw_full/run}"      # sheets/, configs/ written by plan_job.sh
MODE="${1:?usage: run_full.sh --fake|--register|--submit}"
ORDER="light rm_core rm_redraw rm_founder rm_sweep amrm_core amrm_sweep relrm relrmuk"

module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$CODE/psgs/src:$CODE/pathMgr/src:$CODE/falconer:$CODE/simmgr"
CFGDIR="$RUN/configs"
ROOT=$(grep '^project_root:' "$CFGDIR/light.yaml" | sed 's/^project_root: *//')
if [ "$MODE" = "--fake" ]; then   # same configs, a throw-away root
  ROOT="${PSGW_FAKE_ROOT:-/n/scratch/users/n/nur479/psgw_full_fake}"
  rm -rf "$ROOT"; mkdir -p "$ROOT/configs" "$ROOT/bin"
  for f in "$RUN"/configs/*.yaml; do sed "s#^project_root:.*#project_root: $ROOT#" "$f" > "$ROOT/configs/$(basename "$f")"; done
  CFGDIR="$ROOT/configs"
  export FAKE_SBATCH_DIR="$ROOT/fake_sbatch_calls"
  cp "$HERE/../pilot/fake_sbatch.py" "$ROOT/bin/sbatch"; chmod +x "$ROOT/bin/sbatch"; export PATH="$ROOT/bin:$PATH"
fi
[ -f "$ROOT/project_config.yaml" ] || python -m simmgr.cli init --project-root "$ROOT"
for c in $ORDER; do
  SHEET="$RUN/sheets/$c.json"
  SID=$(python -c "from simmgr.sheet import load_sheet, sheet_id; print(sheet_id(load_sheet('$SHEET')))")
  if [ "$MODE" != "--submit" ]; then
    python -m simmgr.cli expand-sheet --project-config "$CFGDIR/$c.yaml" --sheet "$SHEET" > "$ROOT/expand_$c.log"
    echo "== $c: sheet $SID registered ($(tail -1 "$ROOT/expand_$c.log"))"
  fi
  [ "$MODE" = "--register" ] && continue
  python -m simmgr.cli plan --project-config "$CFGDIR/$c.yaml" --sheet "$SID" --chain --resource-model none
  python -m simmgr.cli submit --project-config "$CFGDIR/$c.yaml" --plan latest
done
