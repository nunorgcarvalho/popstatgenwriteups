"""Synthetic reader bundles (``psgs.reader_bundle/1``) for ``fixtures/verify/verify.tex``.

Every state of design 8.3 appears once: for statements confirmed, partly, inconclusive, not run,
discrepancy, error, not checkable, definition and skipped, plus one whose records judged an older
version (stale); for assumptions as expected, attention, inconclusive, not run, not checkable and
skipped. Three bundles are made from the same items:

- ``full``: an evidential run (profile ``full``);
- ``toy``: the same simulation records from a toy run, with psgs's toy states (``state`` from
  evidence only, ``preview_state`` from every record) and no symbolic record;
- ``plan``: a plan that has not been run (no records; every active item not run).

``python tests/verify_bundles.py OUTDIR`` writes ``full.json``, ``toy.json`` and ``plan.json``.
Nothing here comes from a real document or a real run.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

TEX = Path(__file__).resolve().parent / "fixtures" / "verify" / "verify.tex"

SVG = ('<svg class="fig" viewBox="0 0 360 150" role="img" aria-label="deviation within its '
       'tolerance band" xmlns="http://www.w3.org/2000/svg"><line class="ax" x1="46" x2="350" '
       'y1="67" y2="67"/><line class="ax" x1="46" x2="46" y1="10" y2="124"/><text class="tk" '
       'x="42" y="70" text-anchor="end">0</text><rect class="band" x="46" y="60" width="304" '
       'height="14"/><line class="bar v-holds" x1="198" x2="198" y1="80" y2="54"/><circle '
       'class="pt v-holds" cx="198" cy="66" r="3.2"/></svg>')

SCENARIOS = {
    "rm": {"kind": "simulation", "description": "Synthetic random mating: draws from one "
           "population, two offspring per couple.",
           "sizes": {"individuals": 1000, "sites": 200, "generations": 3, "replicates": 6,
                     "profile": "full"}, "digest": "0" * 64, "diagram": None},
    "am": {"kind": "simulation", "description": "Synthetic assortative mating on a trait.",
           "sizes": {"individuals": 1000, "sites": 200, "generations": 3, "replicates": 6,
                     "profile": "full"}, "digest": "1" * 64, "diagram": None},
    "pm": {"kind": "path_model", "description": "A synthetic path model of one draw.",
           "sizes": None, "digest": "2" * 64, "diagram": None},
}


def anchor(kind, value, near=None):
    return {"kind": kind, "value": value, "near": near}


def rec(subject, kind, verdict, method="simulation", scenario="rm", **kw):
    r = {"schema": "psgs.check_result/1", "subject": {"type": kind, "id": subject},
         "check": kw.pop("check", "derived"), "method": method, "verdict": verdict,
         "scenario": scenario, "profile": None if method == "symbolic" else "full",
         "relation": "=", "lhs": None, "rhs": None, "deviation": None, "band": None,
         "diagnosis": None, "flags": [], "messages": [], "rests_on": {}, "table": [],
         "provenance": {"tool": "pathmgr 0" if method == "symbolic" else "popstatgensim 0",
                        "check": f"claim {subject}", "item_digest": "d" + subject}}
    r.update(kw)
    return r


def rollup(state, evidence=(), counts=None, checks=(0, 0), stale=False, by=None, flags=()):
    return {"state": state, "preview_state": None, "evidence": list(evidence),
            "counts": counts or {}, "flags": list(flags), "stale": stale,
            "by_scenario": by or {}, "checks": {"consistent": checks[0], "expected": checks[1]}}


def claim(cid, anc, section, state, records=(), expected=(), status="active", reason=None,
          rests_on=("Synth-A",), kind="claim", **kw):
    it = {"id": f"{kind}:{cid}", "kind": kind, "label": cid, "slug": "item-" + cid.replace(":", "-"),
          "anchor": anc, "section": section, "order": 0, "status": status, "reason": reason,
          "statement": "x", "note": None, "provisional": None, "digest": "d" + cid,
          "expected": list(expected), "rollup": state, "records": list(records)}
    if kind == "claim":
        it.update({"claim_kind": "quantitative", "relation": "=", "for": {}, "scenarios": ["rm"],
                   "methods": sorted({e["method"] for e in expected}) or ["simulation"],
                   "rests_on": list(rests_on), "tolerance": {"rel": 0.02}, "options": {},
                   "in_force": [{"id": "Synth-A", "status": "active", "except_pairs": []},
                                {"id": "Synth-C", "status": "active", "except_pairs": ["mates"]}],
                   "measured_as": {"lhs": "mean(x)", "rhs": "mu"}})
    it.update(kw)
    return it


def exp(method="simulation", scenario="rm", check="derived"):
    return {"scenario": scenario, "method": method, "check": check, "key": None}


def assumption(aid, anc, section, state, records=(), expected=(), status="active", reason=None,
               akind="assumption", scope=None, expect=None, structural=None, **kw):
    it = {"id": f"assumption:{aid}", "kind": "assumption", "label": aid, "slug": "item-" + aid,
          "anchor": anc, "section": section, "order": 0, "status": status, "reason": reason,
          "statement": "x", "note": None, "provisional": None, "digest": "d" + aid,
          "expected": list(expected), "rollup": state, "records": list(records),
          "assumption_kind": akind, "excluded": False, "justifies": [], "in_force": [],
          "expect": expect or {},
          "structural": structural or {"rm": {"verdict": "holds", "because": []}},
          "scope": scope or {"start": anc, "ends": {"kind": "never", "at": None, "by": None},
                             "partial_ends": [], "conditional_ends": []}}
    it.update(kw)
    return it


def items():
    S1, S11, S2 = "1 Model", "1.1 Rows", "2 Change"
    holds = dict(lhs=1.0012, rhs=1.0, deviation=0.0012, band=0.02, diagnosis="confirmed",
                 table=[{"interval": [-0.003, 0.0054], "verdict": "holds"}], svg=SVG,
                 rests_on={"Synth-A": "holds"}, replicates=6, z=0.9, se=0.0013)
    out = [
        assumption("Synth-A", anchor("box", "Synth-A"), S1,
                   rollup("as_expected", ["spec"], {"holds": 1, "violated": 1}, (2, 2),
                          by={"rm": "holds", "am": "violated"}),
                   records=[rec("Synth-A", "assumption", "holds", "spec", check="structural"),
                            rec("Synth-A", "assumption", "violated", "spec", "am",
                                check="structural", flags=["expected_violation"],
                                because=[{"path": "mating", "reason": "mates are chosen on a "
                                          "trait", "pairs": ["mates"]}])],
                   expected=[exp("spec", "rm", "structural"), exp("spec", "am", "structural")],
                   expect={"am": "violated"},
                   structural={"rm": {"verdict": "holds", "because": []},
                               "am": {"verdict": "violated", "because": [
                                   {"path": "mating", "reason": "mates are chosen on a trait",
                                    "pairs": ["mates"]}]}},
                   scope={"start": anchor("box", "Synth-A"),
                          "ends": {"kind": "never", "at": None, "by": None},
                          "partial_ends": [{"kind": "revoked_at", "pairs": ["mates"],
                                            "at": anchor("quote", "Mates are chosen on a "
                                                         "trait")}],
                          "conditional_ends": []},
                   note="An agent's reading of the box.",
                   provisional="Draws are independent within a generation only."),
        assumption("Synth-C", anchor("box", "Synth-C"), S1,
                   rollup("inconclusive", [], {"inconclusive": 1}, (0, 1), by={"rm": "inconclusive"}),
                   records=[rec("Synth-C", "assumption", "inconclusive", lhs=0.004, rhs=0.0,
                                deviation=0.004, band=0.01, replicates_needed=40, svg=SVG)],
                   expected=[exp()],
                   scope={"start": anchor("box", "Synth-C"),
                          "ends": {"kind": "revoked_at", "by": None,
                                   "at": anchor("quote", "We now revoke the "
                                                "\\assumptionid{Synth-C} assumption.")},
                          "partial_ends": [], "conditional_ends": []}),
        assumption("Synth-B", anchor("box", "Synth-B"), S1,
                   rollup("attention", [], {"violated": 1}, (0, 1), by={"rm": "violated"}),
                   records=[rec("Synth-B", "assumption", "violated", lhs=0.3, rhs=0.0,
                                deviation=0.3, band=0.01, flags=["unexpected_violation"])],
                   expected=[exp()], akind="approximation", justifies=["eq:v-one"],
                   scope={"start": anchor("box", "Synth-B"),
                          "ends": {"kind": "until", "by": None,
                                   "at": anchor("section_end", "sec:model")},
                          "partial_ends": [], "conditional_ends": []}),
        claim("eq:v-def", anchor("label", "eq:v-def"), S1, rollup("definition"),
              kind="definition"),
        claim("eq:v-one", anchor("label", "eq:v-one"), S1,
              rollup("confirmed", ["simulation"], {"holds": 1}, (1, 1), by={"rm": "holds"}),
              records=[rec("eq:v-one", "claim", "holds", **holds)], expected=[exp()]),
        claim("eq:v-one/symbolic", anchor("label", "eq:v-one"), S1,
              rollup("confirmed", ["symbolic"], {"holds": 1}, (1, 1), by={"pm": "holds"}),
              records=[rec("eq:v-one/symbolic", "claim", "holds", "symbolic", "pm",
                           lhs="node::xbar", rhs="node::mu", diagnosis="confirmed",
                           flags=["identity"], messages=["identity: the difference simplifies "
                                                         "to zero; this is algebra, not "
                                                         "evidence from data"])],
              expected=[exp("symbolic", "pm")]),
        claim("Q-unbiased", anchor("quote", "It follows that the sample mean is unbiased for "
                                   "every sample size."), S1,
              rollup("not_run"), expected=[exp(), exp("simulation", "am"), exp("symbolic", "pm")]),
        claim("Q-variance", anchor("quote", "The variance of the sample mean falls as the "
                                   "sample grows."), S1,
              rollup("discrepancy", [], {"violated": 1}, (0, 1), by={"rm": "violated"}),
              records=[rec("Q-variance", "claim", "violated", lhs=0.5, rhs=0.4, deviation=0.1,
                           band=0.02, diagnosis="discrepancy",
                           table=[{"interval": [0.08, 0.12], "verdict": "violated"}])],
              expected=[exp()]),
        claim("eq:v-row-a", anchor("label", "eq:v-row-a"), S11,
              rollup("partly", ["simulation"], {"holds": 1}, (1, 2), by={"rm": "holds"}),
              records=[rec("eq:v-row-a", "claim", "holds", **holds)],
              expected=[exp(), exp("simulation", "am")]),
        claim("eq:v-row-b", anchor("label", "eq:v-row-b"), S11,
              rollup("inconclusive", [], {"inconclusive": 1}, (0, 1), by={"rm": "inconclusive"}),
              records=[rec("eq:v-row-b", "claim", "inconclusive", lhs=[0.01, 0.02, 0.0, 0.03, 0.01],
                           rhs=[0, 0, 0, 0, 0], deviation=0.014, band=0.01, replicates_needed=40,
                           messages=["about 40 replicates would resolve it (now 6)"],
                           table=[{"label": k, "lhs": v, "rhs": 0.0} for k, v in
                                  enumerate([0.01, 0.02, 0.0, 0.03, 0.01])], rows_total=200)],
              expected=[exp()]),
        claim("Q-weights", anchor("quote", "The sum of the weights is one.", "eq:v-row-a"), S11,
              rollup("not_checkable"), status="todo",
              reason="A qualitative statement: it needs an operational form."),
        claim("Q-added", anchor("quote", "Here the rows meet the newly added words"), S11,
              rollup("not_run", [], {}, (0, 1), stale=True),
              records=[rec("Q-added", "claim", "holds", **holds)], expected=[exp()]),
        claim("tab:v", anchor("label", "tab:v"), S11,
              rollup("error", [], {"error": 1}, (0, 1), by={"rm": "error"}),
              records=[rec("tab:v", "claim", "error", messages=["the study failed to run"])],
              expected=[exp()]),
        claim("tab:v/parts", anchor("label", "tab:v"), S11, rollup("skipped"), status="skip",
              reason="Checked through its cells."),
        claim("Q-weights-2", anchor("quote", "The sum of the weights is one.", "sec:change"), S2,
              rollup("confirmed", ["simulation"], {"holds": 1}, (1, 1), by={"rm": "holds"}),
              records=[rec("Q-weights-2", "claim", "holds", **holds)], expected=[exp()]),
        assumption("Synth-D", anchor("box", "Synth-D"), S2, rollup("not_run", [], {}, (0, 1)),
                   expected=[exp()],
                   scope={"start": anchor("box", "Synth-D"),
                          "ends": {"kind": "replaced_by", "at": None, "by": "Synth-B"},
                          "partial_ends": [], "conditional_ends": []}),
        assumption("Synth-E", anchor("box", "Synth-E"), S2, rollup("not_checkable"),
                   status="todo", reason="Needs a time-varying effect model."),
        assumption("Synth-F", anchor("box", "Synth-F"), S2, rollup("skipped"), status="skip",
                   reason="Covered by its parts."),
        assumption("I1", anchor("quote", "Every individual is counted once in each generation."),
                   "Ages", rollup("not_run", [], {}, (0, 1)), akind="implicit", expected=[exp()]),
    ]
    for k, it in enumerate(out):
        it["order"] = k
        for r in it["records"]:
            r["provenance"]["item_digest"] = it["digest"]
    stale = next(it for it in out if it["id"] == "claim:Q-added")
    stale["records"][0]["provenance"]["item_digest"] = "an older version"
    return out


def full() -> dict:
    tex = TEX.read_text()
    its = items()
    states: dict[str, int] = {}
    for it in its:
        states[it["rollup"]["state"]] = states.get(it["rollup"]["state"], 0) + 1
    return {
        "schema": "psgs.reader_bundle/1",
        "document": {"tex": "verify.tex", "digest": hashlib.sha256(tex.encode()).hexdigest(),
                     "commit": "synthetic", "coverage": {}, "sync": {}},
        "run": {"profiles": ["full"], "evidential": True, "tools": ["popstatgensim 0", "pathmgr 0"],
                "plan_digest": "p" * 64, "record_schemas": ["psgs.check_result/1"],
                "replicates": {}, "seeds": [], "expected_from": "engine",
                "records": sum(len(i["records"]) for i in its)},
        "conventions": {}, "tolerance": {"z": 3}, "notes": {}, "scenarios": SCENARIOS,
        "symbols": [], "items": its,
        "attention": {"discrepancy": [{"id": "claim:Q-variance"}],
                      "error": [{"id": "claim:tab:v"}],
                      "unexpected_violation": [{"id": "assumption:Synth-B"}]},
        "summary": {"states": states, "records": {}}, "outside": [],
    }


def toy() -> dict:
    """psgs's toy states: simulation records are no evidence, so `state` is what the evidence
    alone gives (not run) and `preview_state` what every record gives."""
    b = full()
    b["run"].update(profiles=["toy"], evidential=False)
    for it in b["items"]:
        it["records"] = [r for r in it["records"] if r["method"] != "symbolic"]
        r = it["rollup"]
        if it["records"] and r["state"] not in ("not_checkable", "skipped", "definition"):
            for x in it["records"]:
                x["profile"] = "toy"
            if it["id"] == "assumption:Synth-A":
                continue        # spec records are evidence in a toy run too (design 8.5)
            r["preview_state"] = r["state"]
            r["state"] = "not_run"
            r["counts"], r["evidence"], r["by_scenario"] = {}, [], {}
        elif it["id"] == "claim:eq:v-one/symbolic":
            r.update(state="not_run", evidence=[], counts={}, by_scenario={},
                     checks={"consistent": 0, "expected": 1})
    b["run"]["records"] = sum(len(i["records"]) for i in b["items"])
    return b


def plan() -> dict:
    b = full()
    for it in b["items"]:
        it["records"] = []
        st = it["rollup"]["state"]
        keep = st if st in ("definition", "not_checkable", "skipped") else "not_run"
        it["rollup"] = rollup(keep, checks=(0, len(it["expected"])))
    b["run"].update(profiles=[], records=0)
    b["attention"] = {}
    return b


BUNDLES = {"full": full, "toy": toy, "plan": plan}


def write(outdir: Path) -> dict[str, Path]:
    outdir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, fn in BUNDLES.items():
        p = outdir / name / "reader.json"
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(fn(), indent=1))
        paths[name] = p
    return paths


if __name__ == "__main__":
    for name, p in write(Path(sys.argv[1])).items():
        print(name, p)
