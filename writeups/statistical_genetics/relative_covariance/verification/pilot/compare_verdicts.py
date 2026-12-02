#!/usr/bin/env python
"""Compare the pilot's judged records with the toy run's, result by result (aggregates only).

Results are matched on (subject type, subject id, check, method, scenario, sweep) and, where one key has
several results (one per measurement of a check), by their order. Prints the verdict transition counts
and, for every pilot result that is violated or an error, the toy verdict of the same result and the
pilot's reason, so that a violation that is new at full size can be told from one that was already there.

usage: compare_verdicts.py PILOT_JUDGED.jsonl TOY_RESULTS.jsonl [--json OUT]
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict


def keyed(path: str) -> dict:
    seen: Counter = Counter()
    out = {}
    for line in open(path):
        r = json.loads(line)
        sweep = json.dumps(r.get("sweep"), sort_keys=True) if r.get("sweep") else ""
        k = (r["subject"]["type"], r["subject"]["id"], r["check"], r["method"], r["scenario"] or "", sweep)
        out[k + (seen[k],)] = r
        seen[k] += 1
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pilot")
    ap.add_argument("toy")
    ap.add_argument("--json")
    a = ap.parse_args()
    pilot, toy = keyed(a.pilot), keyed(a.toy)
    trans = Counter((toy[k]["verdict"] if k in toy else "absent", r["verdict"]) for k, r in pilot.items())
    print("toy -> pilot verdicts:")
    for (t, p), n in sorted(trans.items(), key=lambda x: -x[1]):
        print(f"  {t:>16} -> {p:<16} {n}")
    rows = []
    for k, r in pilot.items():
        if r["verdict"] in ("violated", "error") or (r["verdict"] == "holds" and k in toy and toy[k]["verdict"] == "violated"):
            t = toy.get(k)
            rows.append({"type": k[0], "id": k[1], "check": k[2], "method": k[3], "scenario": k[4], "sweep": k[5], "n": k[6],
                         "pilot": r["verdict"], "diagnosis": r.get("diagnosis"), "toy": t["verdict"] if t else None,
                         "toy_diagnosis": t.get("diagnosis") if t else None,
                         "z": r.get("z"), "deviation": r.get("deviation"), "tolerance": r.get("tolerance"),
                         "reason": (r.get("messages") or [None])[0]})
    by = defaultdict(list)
    for x in rows:
        by[(x["pilot"], x["toy"])].append(x)
    for (p, t), xs in sorted(by.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        print(f"\npilot {p}, toy {t}: {len(xs)}")
        for x in xs:
            z = f" z={x['z']:.3g}" if isinstance(x["z"], (int, float)) else ""
            d = f" [{x['diagnosis']}]" if x["diagnosis"] else ""
            print(f"  {x['type'][:5]} {x['id']} ({x['check']}, {x['method']}, {x['scenario']}{', sweep' if x['sweep'] else ''}){d}{z}: {str(x['reason'])[:160]}")
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"transitions": {f"{t}->{p}": n for (t, p), n in trans.items()}, "rows": rows}, f, indent=1)


if __name__ == "__main__":
    main()
