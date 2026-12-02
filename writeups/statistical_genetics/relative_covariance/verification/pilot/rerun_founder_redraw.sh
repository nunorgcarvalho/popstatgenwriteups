#!/usr/bin/env bash
# Rebuild the four founder-redraw measure nodes of rm_redraw that failed in the pilot (plan_003 array_004:
# graft refused traits effects that differed from the stored ones in the last bits, because the measure ran
# on another CPU class than its parents). Code: psgs 32975c7 plus the graft fix e2d55e8, in
# /n/scratch/users/n/nur479/w183301/psgs (configs/rm_redraw_fix.yaml puts it on the task's PYTHONPATH);
# simmgr v2 4153ae8 in /n/scratch/users/n/nur479/w183301/simmgr. Node ids are unchanged (the measure's
# behavior is the same) and the nodes have no descendants. One node per array task, the class fallbacks
# (not the learned model), so each node's time and memory are its own.
#   rerun_founder_redraw.sh           plan and submit (Slurm)
#   rerun_founder_redraw.sh --plan    plan only
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/w121001}"
FIX="${PSGW_FIX_CODE:-/n/scratch/users/n/nur479/w183301}"
NODES="13a50f8d0900c1fa 2d2f0799a40abf86 6360726715e4ea10 28428dd25d9030de"
module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$FIX/psgs/src:$CODE/pathMgr/src:$FIX/simmgr"
CFG="$HERE/configs/rm_redraw_fix.yaml"
python -m simmgr.cli plan --project-config "$CFG" $(for n in $NODES; do printf -- '--node %s ' "$n"; done) \
  --retry-failed --one-node-per-group --resource-model none
[ "${1:-}" = "--plan" ] && exit 0
python -m simmgr.cli submit --project-config "$CFG" --plan latest
