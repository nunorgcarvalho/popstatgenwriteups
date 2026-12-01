"""Reading the source of a display: its rows, the labels and tags on each row, and the
cross-references inside it. The TeX itself is left as written; KaTeX typesets it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .lexer import lex

# Commands inside math that refer to something else in the document.
MATH_REF_COMMANDS = {"ref", "eqref", "assumptionid", "approximationid"}
MATH_CITE_COMMANDS = {"citep", "citet", "cite"}


@dataclass
class Row:
    """One line of a display: its TeX (labels and number controls removed), the labels it
    carries, whether it is unnumbered (``\\notag``), an explicit ``\\tag``, and the separator
    that ends it (``\\\\`` with any spacing such as ``[4pt]``; empty for the last row)."""

    tex: str = ""
    labels: list[str] = field(default_factory=list)
    notag: bool = False
    tag: str | None = None
    sep: str = ""


@dataclass
class MathRef:
    cmd: str
    target: str          # a label, a box id, or comma-separated citation keys


def _group(toks, i, src):
    """The raw text of the brace group starting at toks[i] (spaces before it skipped)."""
    while i < len(toks) and toks[i].kind == "space":
        i += 1
    if i >= len(toks) or toks[i].kind != "bgroup":
        raise ValueError("expected {")
    depth = 0
    j = i
    while j < len(toks):
        k = toks[j].kind
        if k == "bgroup":
            depth += 1
        elif k == "egroup":
            depth -= 1
            if depth == 0:
                return src[toks[i].end:toks[j].start], j + 1
        j += 1
    raise ValueError("unbalanced {")


def strip_comments(tex: str) -> str:
    """The TeX without ``%`` comments (an escaped ``\\%`` stays)."""
    out = []
    eat_newline = False
    for t in lex(tex):
        if t.kind == "comment":
            eat_newline = True
            continue
        if eat_newline and t.kind == "space":
            eat_newline = False
            continue
        eat_newline = False
        out.append(tex[t.start:t.end])
    return "".join(out)


def analyze(tex: str, split_rows: bool) -> tuple[list[Row], list[MathRef]]:
    """Rows and references of a display body. With ``split_rows`` (``align``), the body is split
    at its top-level ``\\\\``; otherwise it is one row (``equation``, where an ``aligned`` inside
    gets one number)."""
    tex = strip_comments(tex)
    toks = lex(tex)
    rows = [Row()]
    parts: list[str] = []
    refs: list[MathRef] = []
    brace = 0
    env = 0
    i = 0
    while i < len(toks):
        t = toks[i]
        if t.kind == "cs":
            name = t.value
            if name == "label":
                lab, i = _group(toks, i + 1, tex)
                rows[-1].labels.append(lab.strip())
                continue
            if name in ("notag", "nonumber"):
                rows[-1].notag = True
                i += 1
                continue
            if name == "tag":
                j = i + 1
                star = j < len(toks) and toks[j].kind == "text" and toks[j].value.startswith("*")
                if star:
                    j += 1
                body, i = _group(toks, j, tex)
                rows[-1].tag = body if star else f"({body})"
                continue
            if name in MATH_REF_COMMANDS or name in MATH_CITE_COMMANDS:
                target, j = _group(toks, i + 1, tex)
                refs.append(MathRef(name, target.strip()))
                parts.append(tex[t.start:toks[j - 1].end])
                i = j
                continue
            if name == "begin":
                env += 1
            elif name == "end":
                env -= 1
            elif name == "\\" and split_rows and brace == 0 and env == 0:
                sep = "\\\\"
                j = i + 1
                while j < len(toks) and toks[j].kind == "space":
                    j += 1
                if j < len(toks) and toks[j].kind == "lbrack":
                    k = j
                    while k < len(toks) and toks[k].kind != "rbrack":
                        k += 1
                    sep += tex[toks[j].start:toks[k].end]
                    i = k + 1
                else:
                    i += 1
                rows[-1].tex = "".join(parts)
                rows[-1].sep = sep
                rows.append(Row())
                parts = []
                continue
        elif t.kind == "bgroup":
            brace += 1
        elif t.kind == "egroup":
            brace -= 1
        parts.append(tex[t.start:t.end])
        i += 1
    rows[-1].tex = "".join(parts)
    if len(rows) > 1 and not rows[-1].tex.strip() and not rows[-1].labels:
        rows.pop()
        rows[-1].sep = ""
    return rows, refs
