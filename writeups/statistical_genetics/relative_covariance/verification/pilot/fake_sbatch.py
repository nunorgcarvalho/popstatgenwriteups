#!/usr/bin/env python3
"""A fake `sbatch` for dry runs: records each call under $FAKE_SBATCH_DIR and prints a job id.
It runs nothing and submits nothing. It also checks that every dependency names an earlier job."""
import json, os, sys
from pathlib import Path

state = Path(os.environ["FAKE_SBATCH_DIR"])
state.mkdir(parents=True, exist_ok=True)
args = sys.argv[1:]
deps = [a.split(":", 1)[1].split(":") for a in args if a.startswith("--dependency=")]
n = len(list(state.glob("call_*.json")))
job = 5000 + n + 1
for d in (deps[0] if deps else []):
    assert int(d) < job, "a dependency must name a job submitted earlier"
(state / f"call_{job}.json").write_text(json.dumps({"argv": args, "deps": deps[0] if deps else []}))
print(f"{job};fake")
