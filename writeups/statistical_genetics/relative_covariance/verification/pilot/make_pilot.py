#!/usr/bin/env python
"""Write the pilot's simmgr sheets and per-class project configs (no Slurm, no simulation).

The pilot is one population replicate (replicate 0) of every scenario, with all its draws (rm:
99 trait redraws and 4 founder redraws), plus replicate 0 of every sweep value. It is cut from the
full requirements (`check plan --profile full`) into cost classes (CLASSES below); each class is a
sheet plus a project config that differs only in the per-kind resources, because simmgr's
resource fallbacks are per node kind and one scenario mixes 2-hour and 1-minute measure nodes.

usage: make_pilot.py REQUIREMENTS.json OUTDIR [--project-root DIR] [--code DIR] [--python EXE]
  OUTDIR/sheets/<class>.json   the sheets (key order preserved: a sorted-key sheet cannot expand)
  OUTDIR/configs/<class>.yaml  project configs sharing one project root
  OUTDIR/classes.tsv           class, studies, scenarios
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

# Per class: how to pick its studies, the fallback resources per kind (minutes, GB; one core),
# and the plan options. Numbers come from RUN_PLAN.md section 2 (full-size measurements) with
# the safety factors simmgr applies on top (time x1.25, RAM x1.25); see README.md.
CLASSES = json.loads((Path(__file__).with_name("classes.json")).read_text())


def pick(study: dict, rule: dict) -> bool:
    role = study["roles"][0]
    spec = study["spec"]
    if role["scenario"] != rule["scenario"] or role["replicate"] != rule.get("replicate", 0):
        return False
    sweep = role.get("sweep") or {}
    if (rule.get("sweep") or "") != (sweep.get("check") or ""):
        return False
    draws = spec["draws"]
    kind = ("trait_redraw" if draws["traits"] else "founder_redraw" if draws["founders"] else "base")
    return kind in rule.get("draws", ["base"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("requirements")
    ap.add_argument("outdir")
    ap.add_argument("--project-root", default="/n/scratch/users/n/nur479/psgw_pilot/project")
    ap.add_argument("--code", default="/n/scratch/users/n/nur479/w121001")
    ap.add_argument("--python", default="/n/groups/price/nuno/.venv_py13/bin/python")
    a = ap.parse_args()
    from popstatgensim.checks.executors import SimmgrExecutor

    req = json.loads(Path(a.requirements).read_text())
    out = Path(a.outdir)
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    (out / "configs").mkdir(parents=True, exist_ok=True)
    rows = []
    seen: set[str] = set()
    for name, c in CLASSES.items():
        studies = [s for s in req["studies"] if any(pick(s, r) for r in c["select"])]
        assert studies, name
        dups = [s["digest"] for s in studies if s["digest"] in seen]
        assert not dups, (name, "study picked by two classes")
        seen.update(s["digest"] for s in studies)
        sheet = SimmgrExecutor.sheet({**req, "studies": studies}, name=f"psgw-pilot-{name}")
        (out / "sheets" / f"{name}.json").write_text(json.dumps(sheet, indent=1) + "\n")
        kinds = {k: {"time_minutes": v[0], "ram_gb": v[1], "cpus": 1} for k, v in c["resources"].items()}
        cfg = {
            "project_name": "psgw-pilot", "project_root": a.project_root, "class": name,
            "simulator": {"script": "unused.py", "python_executable": "python", "arguments": {}},
            "randomness": {"project_seed": 123456},
            "slurm": {"partition": "short", "account": "", "cpus_per_task": 1, "max_array_size": 1000,
                      "python_executable": a.python,
                      "setup": ("module load gcc/14.2.0 && export OMP_NUM_THREADS=1 "
                                f"PYTHONPATH={a.code}/psgs/src:{a.code}/pathMgr/src")},
            "resources": {"max_job_time_minutes": 720, "min_time_minutes": 5, "default_time_minutes": 10,
                          "default_ram_gb": 2, "min_ram_gb": 1, "max_ram_gb": 64,
                          "safety_time_multiplier": 1.25, "safety_ram_multiplier": 1.25,
                          "oom_retry_multiplier": 2.0, "timeout_retry_multiplier": 2.0, "kinds": kinds},
            "retry": {"max_attempts": 2, "auto": ["not_started_due_to_group_failure", "failed_node"]},
            "paths": {"manifests_dir": "manifests", "registry_dir": "registry", "nodes_dir": "nodes",
                      "plans_dir": "plans", "logs_dir": "logs", "outputs_dir": "outputs",
                      "pilot_sets_dir": "pilot_sets", "resource_models_dir": "resource_models",
                      "state_dir": "state"},
        }
        (out / "configs" / f"{name}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
        rows.append((name, len(studies), c.get("note", "")))
    (out / "classes.tsv").write_text("class\tstudies\tnote\n" + "".join(f"{n}\t{k}\t{t}\n" for n, k, t in rows))
    print(f"{len(seen)} pilot studies in {len(rows)} classes")


if __name__ == "__main__":
    main()
