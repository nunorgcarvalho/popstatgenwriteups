#!/usr/bin/env bash
#SBATCH --partition=short
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=1:30:00
#SBATCH --job-name=psgw_full_plan
# Build the full run's plan (a dry run) and the project, as one sbatch job; submits nothing to Slurm for the run.
#   sbatch -o LOG plan_job.sh HERE [--no-register]
# 1. compile the translation (frozen psgw) and plan the full profile, with the studies' dashboard labels;
# 2. per-class resources (resources.py, from the pilot registry, read-only, and the 010133 profile);
# 3. sheets and configs for every class (make_full.py) into $RUN;
# 4. the whole scheme against a fake sbatch (run_full.sh --fake) and its job list (summarize_calls.py);
# 5. unless --no-register: init the real project root and register the sheets (run_full.sh --register);
# 6. the dashboard sidecars (labels, a not-run panel; card and projects-file entry are written by sidecars.sh).
set -euo pipefail
HERE="${1:?the full/ directory}"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/wfull}"
RUN="${PSGW_FULL_RUN:-/n/scratch/users/n/nur479/psgw_full/run}"
ROOT="${PSGW_FULL_ROOT:-/n/scratch/users/n/nur479/psgw_full/project}"
SIDE="${PSGW_FULL_SIDECARS:-/n/scratch/users/n/nur479/dash_sidecars/full}"
PILOT_CFG="$HERE/../pilot/configs/light.yaml"   # the pilot project (read-only)
TEX_COMMIT=862c66f                              # last commit of relative_covariance.tex at psgw verification dc5bbc6
V="$CODE/psgw/writeups/statistical_genetics/relative_covariance"
mkdir -p "$RUN" "$SIDE"
module load gcc/14.2.0
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$CODE/psgs/src:$CODE/pathMgr/src:$CODE/falconer:$CODE/simmgr"
python -c "import popstatgensim, simmgr; print('psgs', popstatgensim.__file__); print('simmgr', simmgr.__file__)"
cd "$V/verification"
echo "[$(date +%T)] compile"; python -m popstatgensim check compile . --tex ../relative_covariance.tex --commit $TEX_COMMIT -o "$RUN/plan.json"
echo "[$(date +%T)] plan"; python -m popstatgensim check plan "$RUN/plan.json" --profile full -o "$RUN/requirements_full.json"
python -m popstatgensim check labels "$RUN/requirements_full.json" --plan "$RUN/plan.json" -o "$SIDE/labels.jsonl"
cd "$HERE"
echo "[$(date +%T)] resources"
/usr/bin/time -v python resources.py "$RUN/requirements_full.json" "$PILOT_CFG" -o "$RUN/resources.json" --md "$RUN/resources.md" \
  2> "$RUN/resources.time"
echo "[$(date +%T)] sheets and configs"
python make_full.py "$RUN/requirements_full.json" "$RUN/resources.json" "$RUN" --project-root "$ROOT" --code "$CODE"
echo "[$(date +%T)] fake run"
./run_full.sh --fake > "$RUN/fake_run.log" 2>&1
python ../pilot/summarize_calls.py /n/scratch/users/n/nur479/psgw_full_fake/fake_sbatch_calls > "$RUN/fake_calls.tsv" || true
tail -2 "$RUN/fake_calls.tsv"
if [ "${2:-}" != "--no-register" ]; then
  echo "[$(date +%T)] register"; ./run_full.sh --register > "$RUN/register.log" 2>&1; tail -9 "$RUN/register.log"
fi
echo "[$(date +%T)] panel"
python -m popstatgensim check panel "$RUN/plan.json" --report-href "$SIDE/report" -o "$SIDE/panel.json" \
  --title "Verification (full run, not yet run)"
echo "[$(date +%T)] done"
