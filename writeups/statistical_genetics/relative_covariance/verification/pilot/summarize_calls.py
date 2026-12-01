#!/usr/bin/env python3
"""Summarize the sbatch calls a fake-sbatch run recorded: one line per array job, the CPU-hour cap
(tasks x time limit x cpus, what the allocations could use at most), the longest wall limit and the
largest memory. Fails if a job exceeds the ceiling (default 9 h, 128 GB).
usage: summarize_calls.py FAKE_SBATCH_DIR [--max-hours 9] [--max-gb 128]"""
import json, re, sys
from pathlib import Path

d = Path(sys.argv[1])
mh = float(sys.argv[sys.argv.index("--max-hours") + 1]) if "--max-hours" in sys.argv else 9
mg = float(sys.argv[sys.argv.index("--max-gb") + 1]) if "--max-gb" in sys.argv else 128
tot = 0.0; ok = True; longest = 0; mem = 0; ntask = 0
print("job\tplan_array\ttasks\tmem_gb\ttime_h\tafter\tcap_cpu_h")
for f in sorted(d.glob("call_*.json")):
    c = json.loads(f.read_text()); a = c["argv"]
    g = lambda p: next(x.split("=", 1)[1] for x in a if x.startswith(p))
    n = int(g("--array").split("-")[1]); gb = int(g("--mem").rstrip("G"))
    h, m, _ = map(int, g("--time").split(":")); hrs = h + m / 60
    cpus = int(g("--cpus-per-task")); cap = n * hrs * cpus
    tot += cap; ntask += n; longest = max(longest, hrs); mem = max(mem, gb)
    if hrs > mh or gb > mg:
        ok = False
    print(f"{f.stem[5:]}\t{g('--job-name')[7:]}\t{n}\t{gb}\t{hrs:.2f}\t{','.join(c['deps'])}\t{cap:.1f}")
print(f"TOTAL arrays={len(list(d.glob('call_*.json')))} tasks={ntask} cap_cpu_hours={tot:.1f} longest_h={longest:.2f} max_mem_gb={mem}")
print("CEILING", "OK" if ok else f"EXCEEDED (> {mh} h or > {mg} GB)")
sys.exit(0 if ok else 1)
