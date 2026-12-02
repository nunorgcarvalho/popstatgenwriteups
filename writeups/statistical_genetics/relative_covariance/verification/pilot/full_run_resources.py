#!/usr/bin/env python
"""Per-class resources for the full run, from the pilot's trusted figures (no Slurm, no simulation).

What it does:
1. Cuts the full requirements (`check plan --profile full`, 780 studies) into the pilot's cost classes,
   every replicate this time, with the founder-redraw studies of rm in a class of their own
   (`rm_founder`: their measures hold the per-site close-family IBD requests, about an hour each, and
   cannot share the 1-minute fallback of the trait-redraw measures). Each class is expanded with simmgr
   (`expand_sheet`, in memory) and every distinct node is counted once, in the first class that has it.
2. Reads the pilot's attempts from the registry (read-only), each attributed to its class by the project
   config its plan ran with, and keeps per (class, kind) the largest node time of the succeeded attempts and
   the largest *trusted* memory figure (simmgr dashboard rule: the worker's own figure, or a Slurm figure
   only for a task of at least twice the accounting interval; group peaks are upper bounds and count as such).
   Where the pilot has no trusted memory for a kind, the local `/usr/bin/time -v` figure of RUN_PLAN.md
   section 2 stands in (marked `run_plan`).
3. Writes the resources block per class: the per-kind prediction that simmgr multiplies by its safety factor
   (1.25) to get the allocation, chosen so that the allocation is at least twice the observed figure (time:
   at least 15 min for any job; memory: at least 4 GB), at most the user's ceiling (9 h, 128 GB per job;
   12 h for the am_from_rm primary measure, D-0052: the short partition's limit).
   Groups: the class's `max_nodes_per_group` times the per-node time, which is what simmgr allocates.
4. Estimates CPU hours (expected: node count x observed per-node time; cap: allocated time x tasks) and wall
   time (the longest chain population -> traits -> measure).

usage: full_run_resources.py REQUIREMENTS_FULL.json PROJECT_CONFIG -o OUT.json [--md OUT.md]
Run with the frozen psgs and simmgr v2 on PYTHONPATH (see collect_pilot.sh).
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
ORDER = ["light", "rm_core", "rm_redraw", "rm_founder", "rm_sweep", "amrm_core", "amrm_sweep", "relrm", "relrmuk"]
PLAN_CLASS_ALIAS = {"rm_redraw_fix": "rm_founder"}  # the pilot's rebuild of the founder-redraw measures
CEILING_MIN, CEILING_GB = 540, 128
# D-0052 (user, 2026-12-02): the 6 am_from_rm primary measure jobs may use up to 12 h (the short partition's limit);
# every other job stays within 9 h and 128 GB.
CEILING_MIN_BY = {("amrm_core", "measure"): 720}
SAFETY = 1.25
MARGIN = 2.0
FLOOR_MIN, FLOOR_GB = 15, 4
# Full run packing (nodes per array task) for the classes with many small nodes; others one node per task.
GROUPING = {"rm_redraw": 35, "amrm_sweep": 6, "rm_sweep": 6, "light": 6}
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


def study_class(study: dict) -> str | None:
    role, draws = study["roles"][0], study["spec"]["draws"]
    kind = "trait_redraw" if draws["traits"] else "founder_redraw" if draws["founders"] else "base"
    sweep = (role.get("sweep") or {}).get("check") or ""
    for name, c in CLASSES.items():
        for rule in c["select"]:
            if rule["scenario"] == role["scenario"] and (rule.get("sweep") or "") == sweep \
                    and kind in rule.get("draws", ["base"]):
                if name == "rm_redraw" and kind == "founder_redraw":
                    return "rm_founder"
                return name
    return None


def full_counts(req: dict) -> tuple[dict, dict]:
    """Distinct nodes per (class, kind) of the full run, and the studies per class."""
    from popstatgensim.checks.executors import SimmgrExecutor
    from simmgr.sheet import expand_sheet

    by_class: dict[str, list] = defaultdict(list)
    for s in req["studies"]:
        c = study_class(s)
        if c is None:
            raise SystemExit(f"study {s['digest'][:12]} fits no class")
        by_class[c].append(s)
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
    """Per (class, kind): largest node time (min) of succeeded attempts and largest trusted memory (GB)."""
    from simmgr.config import configured_path, load_project_config, registry_path
    from simmgr.dash.facts import rss_trusted

    cfg = load_project_config(config_path)
    plan_class = {}
    for d in configured_path(cfg, "plans_dir").glob("plan_*"):
        m = re.search(r"configs/(\w+)\.yaml", (d / "sbatch_commands.sh").read_text())
        plan_class[d.name] = PLAN_CLASS_ALIAS.get(m.group(1), m.group(1)) if m else None
    conn = sqlite3.connect(f"file:{registry_path(cfg)}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    # the founder-redraw measures and their parents (the redrawn population and its traits)
    founder = set(FOUNDER_NODES)
    for nid in FOUNDER_NODES:
        founder |= {r[0] for r in conn.execute("SELECT parent FROM edges WHERE child = ?", (nid,))}
    out: dict[tuple[str, str], dict] = {}
    for a in conn.execute("SELECT a.*, n.kind FROM attempts a JOIN nodes n ON n.id = a.node_id"):
        a = dict(a)
        c = plan_class.get(a["plan_id"])
        # the founder-redraw nodes ran first inside rm_redraw (plan_003): count them with their own class
        if c == "rm_redraw" and a["node_id"] in founder:
            c = "rm_founder"
        f = out.setdefault((c, a["kind"]), {"n": 0, "time_min": None, "ram_gb": None, "ram_source": None,
                                            "timeouts_at_min": []})
        if a["status"] == "failed_timeout":
            f["timeouts_at_min"].append(a["allocated_time_minutes"])
        if a["status"] != "succeeded" or a["elapsed_seconds"] is None:
            continue
        f["n"] += 1
        t = a["elapsed_seconds"] / 60
        f["time_min"] = max(f["time_min"] or 0, t)
        if rss_trusted(a) and (f["ram_gb"] is None or a["max_rss_gb"] > f["ram_gb"]):
            f["ram_gb"], f["ram_source"] = a["max_rss_gb"], a["max_rss_source"]
    return out


FOUNDER_NODES = {"13a50f8d0900c1fa", "2d2f0799a40abf86", "6360726715e4ea10", "28428dd25d9030de"}


def block(counts: dict, figs: dict) -> dict:
    from simmgr.resources import round_ram_gb, round_time_minutes

    out = {}
    for c in ORDER:
        group = GROUPING.get(c, 1)
        kinds = {}
        for kind in ("population", "traits", "measure"):
            ceiling = CEILING_MIN_BY.get((c, kind), CEILING_MIN)
            n = counts.get((c, kind), 0)
            if not n:
                continue
            f = figs.get((c, kind)) or {}
            t = f.get("time_min")
            ram, src = f.get("ram_gb"), f.get("ram_source")
            plan_peak = RUN_PLAN_PEAK_GB.get((c, kind))
            if plan_peak is not None and (ram is None or src == "group_peak" and plan_peak > ram):
                ram, src = plan_peak, "run_plan"
            if t is None:  # nothing of this kind succeeded in the pilot: no figure to carry
                print(f"warning: no pilot time for {c}/{kind}; left out")
                continue
            per_task = group if kind != "population" else 1
            need_min = max(MARGIN * t * min(per_task, n), FLOOR_MIN)
            alloc_min = min(round_time_minutes(need_min, FLOOR_MIN), ceiling)
            need_gb = max(MARGIN * (ram or 0), FLOOR_GB)
            alloc_gb = min(round_ram_gb(need_gb, FLOOR_GB), CEILING_GB)
            # the prediction per node simmgr is given, so that its allocation (prediction x safety x nodes per
            # task, rounded up by simmgr) is the one above
            pred_min = math.ceil(min(need_min, ceiling) / SAFETY / min(per_task, n) * 10) / 10
            pred_gb = math.ceil(need_gb / SAFETY * 100) / 100
            kinds[kind] = {
                "nodes": n, "nodes_per_task": min(per_task, n),
                "observed_node_min": round(t, 3), "observed_peak_gb": round(ram, 3) if ram else None,
                "peak_source": src, "pilot_attempts": f.get("n", 0),
                "allocated_min": alloc_min, "allocated_gb": alloc_gb,
                "margin_time": round(alloc_min / (t * min(per_task, n)), 2),
                "margin_ram": round(alloc_gb / ram, 2) if ram else None,
                "ceiling_min": ceiling,
                "capped_at_ceiling": need_min > ceiling,
                "block": {"time_minutes": pred_min, "ram_gb": pred_gb, "cpus": 1},
                "expected_cpu_h": n * t / 60,
                "cap_cpu_h": math.ceil(n / min(per_task, n)) * alloc_min / 60,
            }
        out[c] = kinds
    return out


def max_job_time(res: dict) -> dict:
    """Per class, the `resources.max_job_time_minutes` its full-run config needs (the largest ceiling of its kinds)."""
    return {c: max([k["ceiling_min"] for k in kinds.values()] or [CEILING_MIN]) for c, kinds in res.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("requirements")
    ap.add_argument("project_config")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--md")
    a = ap.parse_args()
    req = json.loads(Path(a.requirements).read_text())
    counts, studies = full_counts(req)
    figs = pilot_figures(a.project_config)
    res = block(counts, figs)
    expected = sum(k["expected_cpu_h"] for c in res.values() for k in c.values())
    cap = sum(k["cap_cpu_h"] for c in res.values() for k in c.values())
    chain = max(sum(k["observed_node_min"] for k in c.values() if k) for c in res.values())
    out = {"studies": studies, "studies_total": sum(studies.values()),
           "nodes": {f"{c}/{k}": n for (c, k), n in sorted(counts.items())},
           "classes": res, "max_job_time_minutes": max_job_time(res),
           "expected_cpu_hours": round(expected, 1), "cap_cpu_hours": round(cap, 1),
           "longest_chain_min": round(chain, 1),
           "rule": (f"allocation >= {MARGIN:g}x the largest pilot node figure (time per task: nodes per task x per-node "
                    f"time), at least {FLOOR_MIN} min and {FLOOR_GB} GB, at most {CEILING_MIN} min and {CEILING_GB} GB "
                    f"(D-0052: {', '.join(f'{c}/{k} {m} min' for (c, k), m in CEILING_MIN_BY.items())}); "
                    f"block = allocation / {SAFETY} (simmgr's safety factor) / nodes per task")}
    Path(a.output).write_text(json.dumps(out, indent=1) + "\n")
    if a.md:
        lines = ["| class | kind | nodes | per task | pilot node time (min) | pilot peak (GB, source) | allocation | margin (time, mem) | block (time_minutes, ram_gb) | expected CPU h |",
                 "|---|---|---|---|---|---|---|---|---|---|"]
        for c, kinds in res.items():
            for kind, k in kinds.items():
                cap_note = " (ceiling)" if k["capped_at_ceiling"] else ""
                lines.append(f"| {c} | {kind} | {k['nodes']} | {k['nodes_per_task']} | {k['observed_node_min']:.2f} | "
                             f"{k['observed_peak_gb']} ({k['peak_source']}) | {k['allocated_min']} min{cap_note}, {k['allocated_gb']} GB | "
                             f"{k['margin_time']}x, {k['margin_ram']}x | {k['block']['time_minutes']}, {k['block']['ram_gb']} | "
                             f"{k['expected_cpu_h']:.1f} |")
        lines.append(f"\nExpected {expected:.1f} CPU h; cap (allocated x tasks) {cap:.1f} CPU h; longest chain {chain:.0f} min.")
        Path(a.md).write_text("\n".join(lines) + "\n")
    print(json.dumps({k: out[k] for k in ("studies_total", "expected_cpu_hours", "cap_cpu_hours", "longest_chain_min")}))


if __name__ == "__main__":
    main()
