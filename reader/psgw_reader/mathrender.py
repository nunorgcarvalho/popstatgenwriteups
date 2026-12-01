"""Stage 6: every formula of the tree typeset by KaTeX at build time.

The converter supplies what KaTeX's own counters and macros cannot: the document's macros (read
from ``macros.sty`` and ``config.sty`` and the document body, plus a short fixed table for what
KaTeX lacks), equation numbers written as explicit tags, and links for the references inside
formulas. A formula KaTeX cannot typeset is a build error (fidelity check F5).
"""

from __future__ import annotations

import html as htmlmod
import json
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .tex.ir import Node

READER_DIR = Path(__file__).resolve().parent.parent
RENDER_JS = READER_DIR / "js" / "render_math.mjs"

# What KaTeX lacks or must render differently from LaTeX. Tracked changes and the "adds" color
# become classes, so the page's switches and themes can restyle them.
FIXED_MACROS = {
    "\\add": "\\htmlClass{rev rev-add}{#1}",
    "\\remove": "\\htmlClass{rev rev-del}{#1}",
    "\\adds": "\\htmlClass{adds}{#1}",
    "\\sps": "^{\\text{#1}}",
    "\\textsuperscript": "^{\\text{#1}}",
    "\\bm": "\\boldsymbol{#1}",
}

# Hook for the glossary layer (task T5, glossary.SymbolMatcher.wrap): a function
# (tex, node) -> tex that wraps symbols in \htmlData groups before typesetting. None leaves
# formulas as written. build.py sets it for one run and resets it.
SYMBOL_WRAPPER: Callable[[str, Node], str] | None = None


def _strip_comments(src: str) -> str:
    out = []
    for line in src.splitlines():
        k = -1
        i = 0
        while i < len(line):
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == "%":
                k = i
                break
            i += 1
        out.append(line if k < 0 else line[:k])
    return "\n".join(out)


def _group(src: str, i: int) -> tuple[str, int]:
    while src[i].isspace():
        i += 1
    if src[i] != "{":
        raise ValueError("expected {")
    depth = 0
    j = i
    while j < len(src):
        c = src[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced")


def parse_macros(src: str) -> dict[str, str]:
    """KaTeX macros from the ``\\newcommand``, ``\\renewcommand``, ``\\providecommand`` and
    ``\\DeclareMathOperator`` lines of a source. Definitions with an optional-argument default
    are skipped (KaTeX macros cannot express them)."""
    src = _strip_comments(src)
    macros: dict[str, str] = {}
    pat = r"\\(newcommand|renewcommand|providecommand|DeclareMathOperator)(\*?)\s*"
    for m in re.finditer(pat, src):
        try:
            i = m.end()
            if src[i] == "{":
                name, i = _group(src, i)
            else:
                nm = re.match(r"\\[A-Za-z]+", src[i:])
                if not nm:
                    continue
                name, i = nm.group(0), i + nm.end()
            name = name.strip()
            if not re.fullmatch(r"\\[A-Za-z]+", name):
                continue
            if m.group(1) == "DeclareMathOperator":
                body, _ = _group(src, i)
                macros[name] = ("\\operatorname*{%s}" if m.group(2) else "\\operatorname{%s}") % body
                continue
            while src[i].isspace():
                i += 1
            if src[i] == "[":
                j = src.index("]", i)
                i = j + 1
                while src[i].isspace():
                    i += 1
                if src[i] == "[":
                    continue
            body, _ = _group(src, i)
            macros[name] = body.strip()
        except (ValueError, IndexError):
            continue
    return macros


def collect_macros(sty_files: list[Path], document_src: str) -> dict[str, str]:
    macros: dict[str, str] = {}
    for p in sty_files:
        macros.update(parse_macros(p.read_text()))
    body = document_src.split("\\begin{document}", 1)[-1]
    macros.update(parse_macros(body))
    macros.update(FIXED_MACROS)
    return macros


# -- links and tags ---------------------------------------------------------------------------

_REF_RE = re.compile(r"\\(eqref|ref|assumptionid|approximationid)\s*\{([^{}]*)\}")
_CITE_RE = re.compile(r"\\(citep|citet|cite)\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")


def _tex_text(s: str) -> str:
    return re.sub(r"([#$%&_{}])", r"\\\1", s)


def link_refs(tex: str, node: Node, link_types: dict[str, str]) -> str:
    """Replace references inside a formula by links to their (already resolved) targets."""
    res = {(r["cmd"], r["target"]): r for r in node.get("refs", [])}

    def ref(m: re.Match) -> str:
        r = res.get((m.group(1), m.group(2).strip()))
        if not r or "href" not in r:
            return m.group(0)
        link_types[r["href"]] = r["ref_type"]
        inner = f"\\text{{{_tex_text(r['text'])}}}"
        if r["ref_type"] == "box":
            inner = f"\\textbf{{{_tex_text(r['text'])}}}"
        return f"\\href{{{r['href']}}}{{{inner}}}"

    def cite(m: re.Match) -> str:
        r = res.get((m.group(1), m.group(2).strip()))
        if not r or not r.get("entries"):
            return m.group(0)
        parts = []
        for e in r["entries"]:
            href = "#cite:" + e["key"]
            link_types[href] = "cite"
            parts.append(f"\\href{{{href}}}{{\\text{{{e['number']}}}}}")
        return "\\text{[}" + "\\text{, }".join(parts) + "\\text{]}"

    tex = _REF_RE.sub(ref, tex)
    return _CITE_RE.sub(cite, tex)


def row_id(label: str | None, number: str) -> str:
    return label if label else f"eq-{number}"


def display_tex(node: Node, link_types: dict[str, str]) -> str:
    """The KaTeX source of a display: its rows with their numbers as explicit tags."""
    env = node["env"]
    rows = node["rows"]
    parts = []
    for r in rows:
        body = r["tex"]
        if r["number"] is not None:
            num = _tex_text(r["number"] if r["number"].startswith("(") else f"({r['number']})")
            if node["multiline"]:
                rid = row_id(r["labels"][0] if r["labels"] else None, r["number"])
                body += f" \\tag*{{\\htmlId{{{rid}}}{{\\text{{{num}}}}}}}"
            else:
                body += f" \\tag*{{\\htmlClass{{eqnum}}{{\\text{{{num}}}}}}}"
        parts.append(body + (r["sep"] if r is not rows[-1] else ""))
    tex = "".join(parts)
    if env in ("align", "align*"):
        tex = "\\begin{align*}" + tex + "\\end{align*}"
    tex = link_refs(tex, node, link_types)
    if SYMBOL_WRAPPER is not None:
        tex = SYMBOL_WRAPPER(tex, node)
    return tex


def inline_tex(node: Node, link_types: dict[str, str]) -> str:
    tex = link_refs(node["tex"], node, link_types)
    if SYMBOL_WRAPPER is not None:
        tex = SYMBOL_WRAPPER(tex, node)
    return tex


# -- running KaTeX ----------------------------------------------------------------------------

@dataclass
class MathResult:
    html: dict[int, str] = field(default_factory=dict)       # node id -> KaTeX HTML
    errors: list[dict[str, Any]] = field(default_factory=list)
    katex_version: str | None = None
    count: int = 0


class MathToolError(Exception):
    pass


def typeset(displays: list[Node], inline: list[Node], macros: dict[str, str],
            node_bin: str = "node", workdir: Path | None = None) -> MathResult:
    link_types: dict[str, str] = {}
    items = []
    by_id: dict[str, Node] = {}
    for n in displays:
        items.append({"id": str(n.nid), "tex": display_tex(n, link_types), "display": True})
        by_id[str(n.nid)] = n
    for n in inline:
        items.append({"id": str(n.nid), "tex": inline_tex(n, link_types), "display": False})
        by_id[str(n.nid)] = n
    data = render_items(items, macros, node_bin=node_bin, workdir=workdir)
    res = MathResult(katex_version=data.get("katex"), count=len(items))
    tex_by_id = {it["id"]: it["tex"] for it in items}
    for r in data["results"]:
        n = by_id[r["id"]]
        if "error" in r:
            res.errors.append({"line": n.get("_line") or n.get("line"), "error": r["error"],
                               "tex": tex_by_id[r["id"]][:300]})
            continue
        res.html[n.nid] = postprocess(r["html"], n, link_types)
    return res


def render_items(items: list[dict[str, Any]], macros: dict[str, str], node_bin: str = "node",
                 workdir: Path | None = None) -> dict[str, Any]:
    """One KaTeX run: ``items`` are ``{"id", "tex", "display"}``; the result is
    ``{"katex": version, "results": [{"id", "html"} | {"id", "error"}]}``."""
    with tempfile.TemporaryDirectory(dir=workdir) as td:
        inp = Path(td) / "in.json"
        out = Path(td) / "out.json"
        inp.write_text(json.dumps({"macros": macros,
                                   "items": [{k: it[k] for k in ("id", "tex", "display")}
                                             for it in items]}))
        r = subprocess.run([node_bin, str(RENDER_JS), str(inp), str(out)], capture_output=True,
                           text=True, cwd=READER_DIR)
        if r.returncode != 0:
            raise MathToolError(f"node {RENDER_JS.name} failed: {r.stderr.strip()[-2000:]}")
        return json.loads(out.read_text())


_A_RE = re.compile(r'<a href="(#[^"]*)">')


def postprocess(html: str, node: Node, link_types: dict[str, str]) -> str:
    """Give links and equation tags the attributes of the page contract (5.6)."""

    def a(m: re.Match) -> str:
        href = m.group(1)
        t = link_types.get(href, "")
        ref = htmlmod.escape(href[1:], quote=True)
        return (f'<a class="ref" href="{htmlmod.escape(href, quote=True)}" data-ref="{ref}" '
                f'data-ref-type="{t}">')

    html = _A_RE.sub(a, html)
    if node.type == "display" and node.get("multiline"):
        for r in node["rows"]:
            if r["number"] is None:
                continue
            rid = row_id(r["labels"][0] if r["labels"] else None, r["number"])
            esc = htmlmod.escape(rid, quote=True)
            html = html.replace(
                f'<span class="enclosing" id="{esc}">',
                f'<span class="enclosing eqnum" id="{esc}" data-type="equation" '
                f'data-number="{htmlmod.escape(r["number"], quote=True)}">', 1)
    return html
