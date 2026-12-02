#!/usr/bin/env bash
# Publish the pilot's judgments for the readers: the reader bundle (reader.json, with the report it comes with) and
# the simmgr dashboard's verification panel, with the CURRENT psgs `integration` tooling (the formats are newer than
# the frozen psgs that judged). The plan is the current compiled plan of the translation (same items as c7496cc's,
# with scenario and sweep titles), so the pilot's records, which carry no item digest, show staleness "unknown".
#   publish_pilot.sh [PSGS_SRC]   (default /n/groups/price/nuno/popstatgensim-integration/src)
# Writes /n/scratch/users/n/nur479/dash_sidecars/pilot/{report/,panel.json}, keeping the previous ones as .prev.
set -euo pipefail
PSGS="${1:-/n/groups/price/nuno/popstatgensim-integration/src}"
ROOT="${PSGW_PILOT_ROOT:-/n/scratch/users/n/nur479/psgw_pilot/project}"
SIDE="${PSGW_PILOT_SIDECARS:-/n/scratch/users/n/nur479/dash_sidecars/pilot}"
PLAN="${PSGW_CURRENT_PLAN:-/n/scratch/users/n/nur479/reader_bundle/plan.json}"
source ~/alkes_nuno/.venv_py13/bin/activate
export PYTHONPATH="$PSGS:/n/groups/price/nuno/pathMgr/src"
[ -d "$SIDE/report" ] && { rm -rf "$SIDE/report.prev"; mv "$SIDE/report" "$SIDE/report.prev"; }
[ -f "$SIDE/panel.json" ] && cp "$SIDE/panel.json" "$SIDE/panel.json.prev"
python -m popstatgensim check report "$PLAN" "$ROOT/judge/judged.jsonl" -o "$SIDE/report" \
  --title "relative_covariance verification: full-size pilot (one replicate)"
python -m popstatgensim check panel "$PLAN" "$ROOT/judge/judged.jsonl" --report-href "$SIDE/report" -o "$SIDE/panel.json" \
  --title "Verification (pilot, one replicate)"
cp "$PLAN" "$SIDE/report/plan.json"
cat > "$SIDE/report/SOURCES.txt" <<EOT
Inputs of reader.json (the full-size pilot: one population replicate per scenario; most claims inconclusive by design).
plan.json      current compiled plan of the psgw verification translation (copy of $PLAN; same items as the
               plan at c7496cc that judged the records, plus scenario and sweep titles).
records        $ROOT/judge/judged.jsonl: psgs check judge (frozen psgs 32975c7) of the pilot's measurement records.
               The records predate item digests, so items with records show stale "unknown".
Rebuilt by verification/pilot/publish_pilot.sh with psgs $(cd "$PSGS" && git rev-parse --short HEAD 2>/dev/null || echo "$PSGS") on $(date +%Y-%m-%d).
EOT
echo "reader: $SIDE/report/reader.json; panel: $SIDE/panel.json"
