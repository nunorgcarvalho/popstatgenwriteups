#!/usr/bin/env bash
# Copy the pilot's durable record off scratch: registry, plans, logs, node specs and events, the measure nodes'
# records (the results), the judgments, the report, the reader bundle and the panel. Population and traits
# artifacts (genotypes, effects, values) stay on scratch: they are large and can be rebuilt from the specs.
#   archive_pilot.sh [DEST]      (default /n/groups/price/nuno/psgw_runs/pilot)
# Rerunnable: it refreshes the copy (rsync); it never deletes anything at the destination.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${PSGW_PILOT_ROOT:-/n/scratch/users/n/nur479/psgw_pilot/project}"
DEST="${1:-/n/groups/price/nuno/psgw_runs/pilot}"
SIDE="${PSGW_PILOT_SIDECARS:-/n/scratch/users/n/nur479/dash_sidecars/pilot}"
FIX="${PSGW_FIX_CODE:-/n/scratch/users/n/nur479/w183301}"
mkdir -p "$DEST/project/registry" "$DEST/project/nodes" "$DEST/judge" "$DEST/code"
source ~/alkes_nuno/.venv_py13/bin/activate
# a consistent copy of the live registry (sqlite backup API), plus the pre-collect backups
python - "$ROOT/registry/simmgr.sqlite" "$DEST/project/registry/simmgr.sqlite" <<'PY'
import sqlite3, sys
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close(); src.close()
PY
rsync -a "$ROOT/registry_backups" "$ROOT/plans" "$ROOT/logs" "$ROOT/sheets" "$ROOT/project_config.yaml" "$DEST/project/"
rsync -a "$ROOT"/expand_*.log "$DEST/project/"
# node specs and events for every node; artifact.json everywhere; records.jsonl (the measurement records) of measure nodes
rsync -a --prune-empty-dirs --include='*/' --include='spec.json' --include='events.jsonl' \
  --include='artifact/artifact.json' --include='artifact/records.jsonl' --exclude='*' "$ROOT/nodes/" "$DEST/project/nodes/"
# judgments and report (large JSON compressed)
rsync -a --exclude='results.jsonl' --exclude='judged.jsonl' --exclude='report' "$ROOT/judge/" "$DEST/judge/"
for f in results.jsonl judged.jsonl; do gzip -c "$ROOT/judge/$f" > "$DEST/judge/$f.gz"; done
if [ -d "$ROOT/judge/report" ]; then
  mkdir -p "$DEST/judge/report"
  rsync -a --exclude='results.json' "$ROOT/judge/report/" "$DEST/judge/report/"
  gzip -c "$ROOT/judge/report/results.json" > "$DEST/judge/report/results.json.gz"
fi
# reader bundle and dashboard sidecars
[ -d "$SIDE" ] && rsync -a "$SIDE/" "$DEST/dash_sidecars/"
# the code: what ran, as references (the frozen trees stay on scratch) plus the one patch
cp "$FIX/README.txt" "$DEST/code/README_fix_code.txt"
cp "$FIX/graft_fix_e2d55e8.patch" "$DEST/code/"
cp -r "$HERE" "$DEST/code/pilot_scripts"
cat > "$DEST/README.md" <<'EOF'
# psgw pilot: durable copy

One population replicate of every relative_covariance verification scenario, at full size, run through simmgr on
Slurm on 2026-12-01 (tasks task-20261201-121001, task-20261201-183301 in thesisMgr). Copied off scratch by
`code/pilot_scripts/archive_pilot.sh`.

- `project/`: the simmgr project without the population and traits artifacts: `registry/simmgr.sqlite` (schema 3),
  `registry_backups/` (before the 2026-12-01 collect), `plans/` (with `resource_assessment.tsv`), `logs/`, `sheets/`,
  `nodes/<id>/{spec.json,events.jsonl,artifact/artifact.json}` and the measure nodes' `artifact/records.jsonl`.
- `judge/`: `results.jsonl.gz` (simmgr export of every measurement record), `judged.jsonl.gz` (psgs check_result records),
  `plan.json`, `requirements_*.json`, `resource_assessment.tsv`, `report/` (the frozen psgs report), the comparison with the
  toy run, and the full run's resources (`full_run_resources.{json,md}`).
- `dash_sidecars/`: the dashboard card, labels and panel, and `report/` with `reader.json` (current psgs tooling).
- `code/`: what ran: psgs 32975c7 (+ `graft_fix_e2d55e8.patch` for the four rebuilt founder-redraw measures), psgw
  c7496cc, pathMgr dc500eb, simmgr ce9133d (jobs) and v2 4153ae8 (collect, the rebuild); the pilot's scripts.
EOF
du -sh "$DEST"
