"""Cross-references: every ``\\ref``, ``\\eqref``, ``\\assumptionid``, ``\\approximationid`` and
citation is resolved to its target, so the emitted link carries the target's id and type and
needs no lookup at run time. A reference that resolves to nothing is a failure of check F4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .ir import Node

# The id a target gets in the page (5.6): the document's own names.
BOX_PREFIX = {"assumption": "assumption.", "approximation": "approximation."}
BOX_CMD_KIND = {"assumptionid": "assumption", "approximationid": "approximation"}


@dataclass
class Resolution:
    """What a reference points at: ``href`` (``#id``), ``ref_type`` (``section``,
    ``equation``, ``figure``, ``table``, ``box``, ``cite``) and the printed ``text``."""

    href: str
    ref_type: str
    text: str


@dataclass
class Resolver:
    labels: dict[str, dict[str, Any]]
    boxes: dict[str, Node]
    cites: dict[str, dict[str, str]]          # from the .aux (\bibcite)
    failures: list[str] = field(default_factory=list)

    def label_id(self, name: str) -> str:
        return name

    def ref(self, cmd: str, target: str, line: int | None) -> Resolution | None:
        if cmd in BOX_CMD_KIND:
            box = self.boxes.get(target)
            want = BOX_CMD_KIND[cmd]
            if box is None:
                self._fail(f"\\{cmd}{{{target}}}: no box with this id", line)
                return None
            if box["kind"] != want:
                self._fail(f"\\{cmd}{{{target}}}: the box is an {box['kind']}, so LaTeX's "
                           f"link to {want}.{target} dangles", line)
                return None
            return Resolution("#" + BOX_PREFIX[want] + target, "box", f"[{target}]")
        lab = self.labels.get(target)
        if lab is None:
            self._fail(f"\\{cmd}{{{target}}}: no such label", line)
            return None
        typ = lab["type"]
        ref_type = "equation" if typ in ("equation", "subequations") else typ
        num = lab["number"] or ""
        text = f"({num})" if cmd == "eqref" else num
        return Resolution("#" + self.label_id(target), ref_type, text)

    def cite(self, keys: list[str], line: int | None) -> list[tuple[str, dict[str, str]]]:
        out = []
        for k in keys:
            c = self.cites.get(k)
            if c is None:
                self._fail(f"citation {k!r} is not in the bibliography", line)
                continue
            out.append((k, c))
        return out

    def _fail(self, msg: str, line: int | None) -> None:
        self.failures.append(f"line {line}: {msg}" if line else msg)


def resolve_tree(root: Node, src: str, resolver: Resolver) -> None:
    """Attach ``href``, ``ref_type`` and ``text`` to every ``ref`` node, the cited entries to
    every ``cite`` node, and resolutions to the references inside formulas."""
    from .lexer import line_of

    def line(n: Node) -> int | None:
        if n.src is not None:
            return line_of(src, n.src[0])
        return n.get("_line")

    for n in root.walk():
        if n.type == "ref":
            r = resolver.ref(n["cmd"], n["target"], line(n))
            if r is not None:
                n["href"], n["ref_type"], n["text"] = r.href, r.ref_type, r.text
        elif n.type == "cite":
            n["entries"] = [{"key": k, "number": c["number"], "short": c["short"],
                             "year": c["year"]} for k, c in resolver.cite(n["keys"], line(n))]
        elif n.type in ("math", "display"):
            for r in n.get("refs", []):
                if r["cmd"] in ("citep", "citet", "cite"):
                    keys = [k.strip() for k in r["target"].split(",") if k.strip()]
                    r["entries"] = [{"key": k, "number": c["number"]}
                                    for k, c in resolver.cite(keys, line(n))]
                else:
                    res = resolver.ref(r["cmd"], r["target"], line(n))
                    if res is not None:
                        r["href"], r["ref_type"], r["text"] = res.href, res.ref_type, res.text
