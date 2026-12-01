"""``python -m psgw_reader {doctor,build,check}``: see reader/README.md."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import build


def _print_checks(res: build.Result) -> None:
    for cid in sorted(res.checks):
        c = res.checks[cid]
        detail = c["detail"]
        if isinstance(detail, (list, dict)):
            print(f"{cid} {c['status'].upper():8s} {c['check']}")
            items = detail if isinstance(detail, list) else [detail]
            for d in items[:40]:
                print(f"    {json.dumps(d) if not isinstance(d, str) else d}")
        else:
            print(f"{cid} {c['status'].upper():8s} {c['check']}\n    {detail}")
    for w in res.warnings:
        print(f"warning: {w}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m psgw_reader")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="which tools are present and which stages can run")
    for name, help_ in (("build", "build the site"),
                        ("check", "strict conversion and fidelity checks F1-F5 and F7; no site")):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--doc", type=Path, default=build.DEFAULT_DOC, help="the .tex")
        p.add_argument("--out", type=Path, default=None, help="output folder")
        p.add_argument("--fresh", action="store_true", help="rerun LaTeX even if cached")
        p.add_argument("--node", default="node", help="the node executable")
        p.add_argument("--bundle", type=Path, default=None,
                       help="the verification bundle (reader.json); default: "
                            "verification/report/reader.json beside the document")
        p.add_argument("--glossary", type=Path, default=None,
                       help="the glossary.yaml (default: the one beside the .tex, if any)")
    args = ap.parse_args(argv)

    if args.cmd == "doctor":
        code, rows = build.doctor()
        w = max(len(r[0]) for r in rows)
        for name, status, where in rows:
            print(f"{name:<{w}}  {status:<12} {where}")
        return code

    out = args.out or build.default_out(args.doc)
    code, res = build.run(args.doc, out, write_site=(args.cmd == "build"), fresh=args.fresh,
                          node_bin=args.node, glossary_path=args.glossary,
                          bundle=args.bundle)
    _print_checks(res)
    if args.cmd == "build" and code == 0:
        print(f"site written to {out}/index.html (build report: {out}/build.json)")
    return code


if __name__ == "__main__":
    sys.exit(main())
