#!/usr/bin/env bash
# Copy the full run's durable record off scratch: registry, plans, logs, node specs and events, the measure nodes'
# records (the results), the judgments, the report, the reader bundle and the dashboard sidecars, the run's sheets,
# configs and resources, and the frozen code's provenance. Population and traits artifacts (genotypes, effects, values)
# stay on scratch: large, and rebuildable from the specs. Rerunnable (rsync); never deletes at the destination.
#   archive_full.sh [DEST]      (default /n/groups/price/nuno/psgw_runs/full)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/wfull}"
RUN="${PSGW_FULL_RUN:-/n/scratch/users/n/nur479/psgw_full/run}"
SIDE="${PSGW_FULL_SIDECARS:-/n/scratch/users/n/nur479/dash_sidecars/full}"
ROOT=$(grep '^project_root:' "$RUN/configs/light.yaml" | sed 's/^project_root: *//')
DEST="${1:-/n/groups/price/nuno/psgw_runs/full}"
mkdir -p "$DEST/project/registry" "$DEST/project/nodes" "$DEST/judge" "$DEST/run" "$DEST/code"
source ~/alkes_nuno/.venv_py13/bin/activate
python - "$ROOT/registry/simmgr.sqlite" "$DEST/project/registry/simmgr.sqlite" <<'PY'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close(); src.close()
PY
for d in registry_backups plans logs sheets; do [ -e "$ROOT/$d" ] && rsync -a "$ROOT/$d" "$DEST/project/"; done
rsync -a "$ROOT/project_config.yaml" "$ROOT"/expand_*.log "$DEST/project/" 2>/dev/null || true
rsync -a --prune-empty-dirs --include='*/' --include='spec.json' --include='events.jsonl' \
  --include='artifact/artifact.json' --include='artifact/records.jsonl' --exclude='*' "$ROOT/nodes/" "$DEST/project/nodes/"
rsync -a --exclude='results.jsonl' --exclude='judged.jsonl' --exclude='report' "$ROOT/judge/" "$DEST/judge/"
for f in results.jsonl judged.jsonl; do [ -f "$ROOT/judge/$f" ] && gzip -c "$ROOT/judge/$f" > "$DEST/judge/$f.gz"; done
if [ -d "$ROOT/judge/report" ]; then
  mkdir -p "$DEST/judge/report"
  rsync -a --exclude='results.json' "$ROOT/judge/report/" "$DEST/judge/report/"
  [ -f "$ROOT/judge/report/results.json" ] && gzip -c "$ROOT/judge/report/results.json" > "$DEST/judge/report/results.json.gz"
fi
rsync -a "$RUN/" "$DEST/run/"
[ -d "$SIDE" ] && rsync -a "$SIDE/" "$DEST/dash_sidecars/"
cp "$CODE/README.txt" "$DEST/code/README_frozen_code.txt"
rsync -a "$HERE/" "$DEST/code/full_scripts/"
cat > "$DEST/README.md" <<'EOF'
# psgw full run: durable copy

The full-size verification run of relative_covariance.tex (every scenario at its full replicate count, with all draws
and sweeps) through simmgr on Slurm (thesisMgr task-20261202-010134). Copied off scratch by `code/full_scripts/archive_full.sh`.

- `project/`: the simmgr project without the population and traits artifacts: `registry/simmgr.sqlite`, `plans/` (with
  `resource_assessment.tsv`), `logs/`, `nodes/<id>/{spec.json,events.jsonl,artifact/artifact.json}` and the measure
  nodes' `artifact/records.jsonl`.
- `judge/`: `results.jsonl.gz` (simmgr export of every measurement record), `judged.jsonl.gz` (psgs check_result records),
  `symbolic.jsonl` (pathMgr), `plan.json`, `requirements_full.json`, `resource_assessment.tsv`, `report/` (frozen psgs
  report with `reader.json`), `compare_pilot.{txt,json}` (verdicts against the pilot's).
- `run/`: the compiled plan, the full requirements, the per-class sheets, configs and resources (`resources.{json,md}`),
  the fake-sbatch dry run's job list, and the job logs.
- `dash_sidecars/`: the dashboard card, labels, panel and projects-file entry, and the report copy.
- `code/`: what ran (`README_frozen_code.txt`: psgs a1aec6a, simmgr v2 4153ae8, psgw dc5bbc6, pathMgr dc500eb,
  falconer 3cf6198, frozen by git archive) and the run's scripts.
EOF
du -sh "$DEST"
