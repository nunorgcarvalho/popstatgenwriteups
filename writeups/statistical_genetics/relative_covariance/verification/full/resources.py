#!/usr/bin/env python
"""Per-class resources for the full run (no Slurm, no simulation).

Same rule as the pilot's `../pilot/full_run_resources.py` (RUN_PLAN section 7), re-derived for the code that runs now
(psgs integration a1aec6a: latest-3 Max-MRCAs, all-pairs N_e, the n_units speedup of by=site requests):

1. Cuts the full requirements (`check plan --profile full`) into the cost classes of `classes.json` (every replicate)
   and expands each class with simmgr (in memory); every distinct node is counted once, in the first class that has it.
2. Per (class, kind), the figure to size from is the pilot's largest succeeded node time and largest trusted memory
   (read-only from the pilot registry; the simmgr dashboard's trust rule), with one replacement: the am_from_rm
   primary measure is sized from its profile with the current plan (task-20261202-010133, job 61501230: 75.0 min,
   peak 3.09 GB, before the n_units speedup), not the pilot's 306 min (which included the base-1 Max-MRCAs and
   Unrelated-mates requests, about 3.8 h). No other figure is lowered for the n_units speedup: allocations stay at
   least twice a time that was measured with code at least as slow as what runs now.
3. Allocation per array task >= 2x (nodes per task x figure), at least 15 min and 4 GB, at most 9 h and 128 GB
   (D-0052 allows 12 h for the am_from_rm primary measure only if needed; it is not needed now). The block is the
   per-node prediction simmgr multiplies by its safety factor 1.25 (and by the nodes of a group) and rounds up.
4. CPU hours: expected (node count x figure), a likely figure with the n_units speedup applied where it is known to
   dominate (founder-redraw measures: all four requests are by=site; am_from_rm primary: 42.3 of 75 min by=site), and
   the cap (allocation x tasks). Wall time: the longest chain population -> traits -> measure.

usage: resources.py REQUIREMENTS_FULL.json PILOT_PROJECT_CONFIG -o OUT.json [--md OUT.md]
Run with the frozen psgs and simmgr v2 on PYTHONPATH.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLASSES = json.loads((HERE / "classes.json").read_text())
ORDER = list(CLASSES)
PLAN_CLASS_ALIAS = {"rm_redraw_fix": "rm_founder"}  # the pilot's rebuild of the founder-redraw measures
CEILING_MIN, CEILING_GB = 540, 128
CEILING_MIN_BY = {("amrm_core", "measure"): 720}  # D-0052: a cap, used only if 2x the figure needs it
SAFETY, MARGIN = 1.25, 2.0
FLOOR_MIN, FLOOR_GB = 15, 4
# The am_from_rm primary measure with the current plan (task-20261202-010133, job 61501230, 1 thread, compute-b).
PROFILE = {("amrm_core", "measure"): {"time_min": 75.0, "ram_gb": 3.09, "source": "profile 61501230"}}
# Likely speedup of the n_units change (b932404) where by=site requests dominate: by=site requests 1.6 to 2.4x faster.
LIKELY_FACTOR = {("rm_founder", "measure"): 1 / 2.0,                       # four by=site requests
                 ("amrm_core", "measure"): (75.0 - 42.3 / 2) / 75.0}       # 42.3 of 75 min by=site
# RUN_PLAN.md section 2 (`/usr/bin/time -v`, full size): peak GB where the pilot has no trusted figure.
RUN_PLAN_PEAK_GB = {
    ("light", "population"): 0.5, ("light", "traits"): 0.2, ("light", "measure"): 1.0,
    ("rm_core", "population"): 0.7, ("rm_core", "traits"): 0.9, ("rm_core", "measure"): 1.9,
    ("rm_redraw", "population"): 1.2, ("rm_redraw", "traits"): 0.9, ("rm_redraw", "measure"): 0.9,
    ("rm_founder", "population"): 1.2, ("rm_founder", "traits"): 0.9, ("rm_founder", "measure"): 1.9,
    ("rm_sweep", "population"): 0.7, ("rm_sweep", "traits"): 0.9, ("rm_sweep", "measure"): 1.6,
    ("amrm_core", "population"): 2.3, ("amrm_sweep", "population"): 2.3, ("amrm_sweep", "measure"): 2.3,
    ("relrm", "population"): 0.8, ("relrm", "traits"): 0.9, ("relrmuk", "population"): 0.8, ("relrmuk", "traits"): 0.9,
}
FOUNDER_NODES = {"13a50f8d0900c1fa", "2d2f0799a40abf86", "6360726715e4ea10", "28428dd25d9030de"}  # pilot ids


def draw_kind(study: dict) -> str:
    draws = study["spec"]["draws"]
    return "trait_redraw" if draws["traits"] else "founder_redraw" if draws["founders"] else "base"


def study_class(study: dict) -> str | None:
    role = study["roles"][0]
    sweep = (role.get("sweep") or {}).get("check") or ""
    for name, c in CLASSES.items():
        for rule in c["select"]:
            if rule["scenario"] == role["scenario"] and (rule.get("sweep") or "") == sweep \
                    and draw_kind(study) in rule.get("draws", ["base"]):
                return name
    return None


def split(req: dict) -> dict[str, list]:
    by_class: dict[str, list] = defaultdict(list)
    for s in req["studies"]:
        c = study_class(s)
        if c is None:
            raise SystemExit(f"study {s['digest'][:12]} fits no class")
        by_class[c].append(s)
    return by_class


def full_counts(req: dict) -> tuple[dict, dict]:
    """Distinct nodes per (class, kind) of the full run, and the studies per class."""
    from popstatgensim.checks.executors import SimmgrExecutor
    from simmgr.sheet import expand_sheet

    by_class = split(req)
    owner: dict[str, str] = {}
    kinds: dict[str, str] = {}
    for c in ORDER:
        sheet = SimmgrExecutor.sheet({**req, "studies": by_class[c]}, name=f"psgw-full-{c}")
        for node in expand_sheet(sheet).nodes:
            owner.setdefault(node.id, c)
            kinds[node.id] = node.kind
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for nid, c in owner.items():
        counts[(c, kinds[nid])] += 1
    return dict(counts), {c: len(v) for c, v in by_class.items()}


def pilot_figures(config_path: str) -> dict:
    """Per (class, kind) in the pilot: largest node time (min) of succeeded attempts, largest trusted memory (GB)."""
    from simmgr.config import configured_path, load_project_config, registry_path
    from simmgr.dash.facts import rss_trusted

    cfg = load_project_config(config_path)
    plan_class = {}
    for d in configured_path(cfg, "plans_dir").glob("plan_*"):
        m = re.search(r"configs/(\w+)\.yaml", (d / "sbatch_commands.sh").read_text())
        plan_class[d.name] = PLAN_CLASS_ALIAS.get(m.group(1), m.group(1)) if m else None
    conn = sqlite3.connect(f"file:{registry_path(cfg)}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    founder = set(FOUNDER_NODES)
    for nid in FOUNDER_NODES:
        founder |= {r[0] for r in conn.execute("SELECT parent FROM edges WHERE child = ?", (nid,))}
    out: dict[tuple[str, str], dict] = {}
    for a in conn.execute("SELECT a.*, n.kind FROM attempts a JOIN nodes n ON n.id = a.node_id"):
        a = dict(a)
        c = plan_class.get(a["plan_id"])
        if c == "rm_redraw" and a["node_id"] in founder:  # the founder-redraw nodes ran inside rm_redraw first
            c = "rm_founder"
        f = out.setdefault((c, a["kind"]), {"n": 0, "time_min": None, "ram_gb": None, "ram_source": None})
        if a["status"] != "succeeded" or a["elapsed_seconds"] is None:
            continue
        f["n"] += 1
        f["time_min"] = max(f["time_min"] or 0, a["elapsed_seconds"] / 60)
        if rss_trusted(a) and (f["ram_gb"] is None or a["max_rss_gb"] > f["ram_gb"]):
            f["ram_gb"], f["ram_source"] = a["max_rss_gb"], a["max_rss_source"]
    conn.close()
    return out


def block(counts: dict, figs: dict) -> dict:
    from simmgr.resources import round_ram_gb, round_time_minutes

    out = {}
    for c in ORDER:
        group = CLASSES[c].get("group", 1)
        kinds = {}
        for kind in ("population", "traits", "measure"):
            n = counts.get((c, kind), 0)
            if not n:
                continue
            ceiling = CEILING_MIN_BY.get((c, kind), CEILING_MIN)
            f = dict(figs.get((c, kind)) or {})
            t, ram, src, tsrc = f.get("time_min"), f.get("ram_gb"), f.get("ram_source"), "pilot"
            plan_peak = RUN_PLAN_PEAK_GB.get((c, kind))
            if plan_peak is not None and (ram is None or src == "group_peak" and plan_peak > ram):
                ram, src = plan_peak, "run_plan"
            if (c, kind) in PROFILE:
                p = PROFILE[(c, kind)]
                t, tsrc = p["time_min"], p["source"]
                if ram is None or p["ram_gb"] > ram:
                    ram, src = p["ram_gb"], p["source"]
            if t is None:
                raise SystemExit(f"no figure for {c}/{kind}")
            per_task = min(group, n)
            need_node = max(MARGIN * t, FLOOR_MIN / per_task)
            need_task = need_node * per_task
            if need_task > CEILING_MIN and ceiling == CEILING_MIN:
                raise SystemExit(f"{c}/{kind}: {need_task:.0f} min per task passes the 9 h ceiling; lower the group")
            alloc_min = min(round_time_minutes(need_task, FLOOR_MIN), ceiling)
            need_gb = max(MARGIN * (ram or 0), FLOOR_GB)
            alloc_gb = min(round_ram_gb(need_gb, FLOOR_GB), CEILING_GB)
            pred_min = math.ceil(need_node / SAFETY * 10) / 10
            pred_gb = math.ceil(need_gb / SAFETY * 100) / 100
            tasks = math.ceil(n / per_task)
            kinds[kind] = {
                "nodes": n, "nodes_per_task": per_task, "tasks": tasks,
                "figure_node_min": round(t, 3), "figure_source": tsrc,
                "figure_peak_gb": round(ram, 3) if ram else None, "peak_source": src,
                "allocated_min": alloc_min, "allocated_gb": alloc_gb,
                "margin_time": round(alloc_min / (t * per_task), 2), "margin_ram": round(alloc_gb / ram, 2) if ram else None,
                "ceiling_min": ceiling,
                "block": {"time_minutes": pred_min, "ram_gb": pred_gb, "cpus": 1},
                "expected_cpu_h": n * t / 60,
                "likely_cpu_h": n * t * LIKELY_FACTOR.get((c, kind), 1.0) / 60,
                "cap_cpu_h": tasks * alloc_min / 60,
            }
        out[c] = kinds
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("requirements")
    ap.add_argument("pilot_config")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--md")
    a = ap.parse_args()
    req = json.loads(Path(a.requirements).read_text())
    counts, studies = full_counts(req)
    res = block(counts, pilot_figures(a.pilot_config))
    tot = lambda key: sum(k[key] for c in res.values() for k in c.values())
    chain = max(sum(k["figure_node_min"] * k["nodes_per_task"] for k in c.values()) for c in res.values())
    longest = max(((c, k["figure_node_min"] * k["nodes_per_task"]) for c, kk in res.items()
                   for kind, k in kk.items()), key=lambda x: x[1])
    out = {"studies": studies, "studies_total": sum(studies.values()),
           "nodes": {f"{c}/{k}": n for (c, k), n in sorted(counts.items())},
           "classes": res,
           "max_job_time_minutes": {c: max([k["ceiling_min"] if k["allocated_min"] > CEILING_MIN else CEILING_MIN
                                            for k in kk.values()]) for c, kk in res.items()},
           "max_nodes_per_group": {c: CLASSES[c].get("group", 1) for c in ORDER},
           "tasks": tot("tasks"),
           "expected_cpu_hours": round(tot("expected_cpu_h"), 1), "likely_cpu_hours": round(tot("likely_cpu_h"), 1),
           "cap_cpu_hours": round(tot("cap_cpu_h"), 1),
           "longest_chain_min": round(chain, 1), "longest_task": {"class": longest[0], "min": round(longest[1], 1)},
           "max_allocated_min": max(k["allocated_min"] for c in res.values() for k in c.values()),
           "max_allocated_gb": max(k["allocated_gb"] for c in res.values() for k in c.values()),
           "rule": (f"allocation per task >= {MARGIN:g}x (nodes per task x figure), at least {FLOOR_MIN} min and "
                    f"{FLOOR_GB} GB, at most {CEILING_MIN} min and {CEILING_GB} GB (D-0052: amrm_core/measure up to 720 "
                    f"min only if needed); figure = pilot's largest succeeded node time and trusted peak, except "
                    f"amrm_core/measure from the 010133 profile; block = per-node need / {SAFETY}")}
    Path(a.output).write_text(json.dumps(out, indent=1) + "\n")
    if a.md:
        lines = ["| class | kind | nodes | per task | tasks | figure node time (min, source) | figure peak (GB, source) | "
                 "allocation | margin (time, mem) | block (time_minutes, ram_gb) | expected CPU h | likely CPU h |",
                 "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for c, kinds in res.items():
            for kind, k in kinds.items():
                lines.append(f"| {c} | {kind} | {k['nodes']} | {k['nodes_per_task']} | {k['tasks']} | "
                             f"{k['figure_node_min']:.2f} ({k['figure_source']}) | {k['figure_peak_gb']} ({k['peak_source']}) | "
                             f"{k['allocated_min']} min, {k['allocated_gb']} GB | {k['margin_time']}x, {k['margin_ram']}x | "
                             f"{k['block']['time_minutes']}, {k['block']['ram_gb']} | {k['expected_cpu_h']:.1f} | "
                             f"{k['likely_cpu_h']:.1f} |")
        lines.append(f"\n{out['studies_total']} studies, {out['tasks']} array tasks. Expected {out['expected_cpu_hours']} "
                     f"CPU h (likely {out['likely_cpu_hours']} with the n_units speedup); cap (allocation x tasks) "
                     f"{out['cap_cpu_hours']} CPU h; longest chain {chain:.0f} min; largest allocation "
                     f"{out['max_allocated_min']} min, {out['max_allocated_gb']} GB.")
        Path(a.md).write_text("\n".join(lines) + "\n")
    print(json.dumps({k: out[k] for k in ("studies_total", "tasks", "expected_cpu_hours", "likely_cpu_hours",
                                          "cap_cpu_hours", "longest_chain_min", "max_allocated_min", "max_allocated_gb")}))


if __name__ == "__main__":
    main()
