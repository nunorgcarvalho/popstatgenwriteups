#!/usr/bin/env bash
# Collect the full run: update attempts from Slurm and the group logs, rewrite every plan's resource assessment,
# and print the node status counts. Light (reads Slurm and the registry); safe while jobs run.
#   collect_full.sh [--export]   --export also writes judge/results.jsonl (every measurement record)
set -euo pipefail
CODE="${PSGW_CODE:-/n/scratch/users/n/nur479/wfull}"
RUN="${PSGW_FULL_RUN:-/n/scratch/users/n/nur479/psgw_full/run}"
CFGDIR="$RUN/configs"
ROOT=$(grep '^project_root:' "$CFGDIR/light.yaml" | sed 's/^project_root: *//')
OUT="$ROOT/judge"; mkdir -p "$OUT"
source ~/alkes_nuno/.venv_py13/bin/activate
export OMP_NUM_THREADS=1 PYTHONPATH="$CODE/psgs/src:$CODE/pathMgr/src:$CODE/falconer:$CODE/simmgr"
for c in light rm_core rm_redraw rm_founder rm_sweep amrm_core amrm_sweep relrm relrmuk; do
  python -m simmgr.cli collect --project-config "$CFGDIR/$c.yaml" > "$OUT/collect_$c.log" 2>&1 || { echo "collect $c failed"; tail -5 "$OUT/collect_$c.log"; }
done
python - "$CFGDIR/light.yaml" "$OUT" <<'PY'
import sqlite3, sys
from collections import Counter
from pathlib import Path
from simmgr.config import configured_path, load_project_config, registry_path
from simmgr.collect import write_resource_assessment
cfg = load_project_config(sys.argv[1]); out = Path(sys.argv[2])
plans = sorted(configured_path(cfg, "plans_dir").glob("plan_*"))
rows, head = [], None
for d in plans:
    write_resource_assessment(cfg, d.name)
    f = d / "resource_assessment.tsv"
    if f.exists():
        lines = f.read_text().splitlines()
        head = head or lines[0]; rows += lines[1:]
if head:
    (out / "resource_assessment.tsv").write_text("\n".join([head] + rows) + "\n")
conn = sqlite3.connect(f"file:{registry_path(cfg)}?mode=ro", uri=True)
c = Counter(conn.execute("SELECT kind, status FROM nodes").fetchall())
for (k, s), n in sorted(c.items()):
    print(f"node\t{k}\t{s}\t{n}")
a = Counter(r[0] for r in conn.execute("""SELECT status FROM attempts a WHERE attempt = (
    SELECT MAX(attempt) FROM attempts b WHERE b.node_id = a.node_id)"""))
print("latest attempts:", dict(a))
verdicts = Counter(r.split("\t")[head.split("\t").index("verdict")] for r in rows) if head and "verdict" in head else {}
print("assessment verdicts:", dict(verdicts))
PY
if [ "${1:-}" = "--export" ]; then
  python -m simmgr.cli export-results --project-config "$CFGDIR/light.yaml" -o "$OUT/results.jsonl"
  echo "records: $(wc -l < "$OUT/results.jsonl") lines in $OUT/results.jsonl"
fi
