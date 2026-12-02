#!/usr/bin/env python
"""Write the full run's simmgr sheets and per-class project configs (no Slurm, no simulation).

Every study of the full requirements (`check plan --profile full`) goes to one cost class of `classes.json`
(the same cut as `resources.py`); each class is a sheet plus a project config that differs from the others only
in its per-kind resources (`resources.json`, from `resources.py`) and its group size. All configs share one
project root. Sheets are written with key order preserved (psgs 3195727 fixed write_sheet the same way).

usage: make_full.py REQUIREMENTS.json RESOURCES.json OUTDIR --project-root DIR --code DIR [--python EXE]
  OUTDIR/sheets/<class>.json, OUTDIR/configs/<class>.yaml, OUTDIR/classes.tsv
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from resources import CLASSES, ORDER, split  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("requirements")
    ap.add_argument("resources")
    ap.add_argument("outdir")
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--code", required=True, help="frozen code root (psgs, pathMgr, falconer, simmgr)")
    ap.add_argument("--python", default="/n/groups/price/nuno/.venv_py13/bin/python")
    a = ap.parse_args()
    from popstatgensim.checks.executors import SimmgrExecutor

    req = json.loads(Path(a.requirements).read_text())
    res = json.loads(Path(a.resources).read_text())
    out = Path(a.outdir)
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    (out / "configs").mkdir(parents=True, exist_ok=True)
    by_class = split(req)
    rows = []
    for name in ORDER:
        studies = by_class[name]
        assert studies, name
        sheet = SimmgrExecutor.sheet({**req, "studies": studies}, name=f"psgw-full-{name}")
        (out / "sheets" / f"{name}.json").write_text(json.dumps(sheet, indent=1) + "\n")
        kinds = {k: v["block"] for k, v in res["classes"][name].items()}
        cfg = {
            "project_name": "psgw-full", "project_root": a.project_root, "class": name,
            "simulator": {"script": "unused.py", "python_executable": "python", "arguments": {}},
            "randomness": {"project_seed": 123456},
            "slurm": {"partition": "short", "account": "", "cpus_per_task": 1, "max_array_size": 1000,
                      "python_executable": a.python,
                      "setup": ("module load gcc/14.2.0 && export OMP_NUM_THREADS=1 "
                                f"PYTHONPATH={a.code}/psgs/src:{a.code}/pathMgr/src:{a.code}/falconer")},
            "resources": {"max_job_time_minutes": res["max_job_time_minutes"][name],
                          "max_nodes_per_group": res["max_nodes_per_group"][name],
                          "min_time_minutes": 15, "default_time_minutes": 30,
                          "default_ram_gb": 4, "min_ram_gb": 4, "max_ram_gb": 128,
                          "safety_time_multiplier": 1.25, "safety_ram_multiplier": 1.25,
                          "oom_retry_multiplier": 2.0, "timeout_retry_multiplier": 2.0, "kinds": kinds},
            "retry": {"max_attempts": 2, "auto": ["not_started_due_to_group_failure", "failed_node"]},
            "paths": {"manifests_dir": "manifests", "registry_dir": "registry", "nodes_dir": "nodes",
                      "plans_dir": "plans", "logs_dir": "logs", "outputs_dir": "outputs",
                      "pilot_sets_dir": "pilot_sets", "resource_models_dir": "resource_models",
                      "state_dir": "state"},
        }
        (out / "configs" / f"{name}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
        rows.append((name, len(studies), CLASSES[name].get("note", "")))
    (out / "classes.tsv").write_text("class\tstudies\tnote\n" + "".join(f"{n}\t{k}\t{t}\n" for n, k, t in rows))
    print(f"{sum(r[1] for r in rows)} studies in {len(rows)} classes")


if __name__ == "__main__":
    main()
