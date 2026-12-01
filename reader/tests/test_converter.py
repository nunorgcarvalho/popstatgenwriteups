"""The converter (design 4.2 to 4.4) on synthetic sources: one test per row of the table of
constructs in 4.2, plus strictness, coverage and numbering. No test stores the user's .tex."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _helpers  # noqa: E402,F401  (path setup)

from psgw_reader.build import convert  # noqa: E402
from psgw_reader.tex.ir import Node  # noqa: E402
from psgw_reader.tex.parser import Parser, State, TexError, coverage, finalize_sources  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic.tex"

PRE = "\\documentclass{article}\n\\numberwithin{equation}{section}\n\\begin{document}\n"
POST = "\n\\end{document}\n"


def conv(body: str):
    src = PRE + body + POST
    ps = Parser(src, State(path="t.tex"))
    root = ps.parse_document()
    finalize_sources(ps, root)
    return ps, root


def nodes(root: Node, typ: str) -> list[Node]:
    return [n for n in root.walk() if n.type == typ]


def text(root: Node) -> str:
    return "".join(n["text"] for n in root.walk() if n.type == "text")


@pytest.fixture(scope="module")
def synth():
    c = convert(FIXTURE)
    return c


# -- 4.2 structure ------------------------------------------------------------------------------

def test_structure(synth):
    root, st = synth.root, synth.parser.st
    secs = nodes(root, "section")
    by_title = {"".join(t["text"] for t in s["title"] if t.type == "text"): s for s in secs}
    assert by_title["Opening"]["number"] == "0"           # \setcounter{section}{-1}
    assert by_title["Lists"]["number"] == "0.1"
    assert by_title["Deep"]["number"] == "0.1.1"
    assert by_title["Run-in"]["number"] is None and by_title["Run-in"]["level"] == 4
    assert by_title["Appendix one"]["number"] == "A" and by_title["Appendix one"]["appendix"]
    assert by_title["Appendix two"]["number"] == "B"
    assert st.labels["sec:lists"]["number"] == "0.1"
    # nesting: the subsection is inside its section
    opening = by_title["Opening"]
    assert by_title["Lists"] in opening.children
    title = nodes(root, "title")[0]
    assert title["title"] == "Synthetic Fixture" and title["date_text"]


# -- 4.2 text -------------------------------------------------------------------------------

def test_text_commands(synth):
    root = synth.root
    t = text(root)
    assert "a\u00a0tie" in t and "1\u20132" in t and "\u201cdouble\u201d" in t
    assert "\u2018single\u2019" in t and "50%" in t and "control space" in t
    assert [n.type for n in nodes(root, "strong")][:1] == ["strong"]
    assert nodes(root, "emph") and nodes(root, "code")


def test_paragraphs_and_continuations():
    _, root = conv("One line\nsame paragraph.\n\nNew paragraph\n$$ a $$\ncontinued.")
    paras = nodes(root, "paragraph")
    assert len(paras) == 2
    kinds = [c.type for c in paras[1].children]
    assert "display" in kinds and kinds[-1] == "text"


def test_lists(synth):
    lists = nodes(synth.root, "list")
    assert [l["ordered"] for l in lists] == [False, True]
    assert lists[0]["options"] == "nosep"
    assert [len(l.children) for l in lists] == [2, 2]


# -- 4.2 references -------------------------------------------------------------------------

def test_references_parse(synth):
    refs = nodes(synth.root, "ref")
    cmds = {r["cmd"] for r in refs}
    assert {"ref", "eqref", "assumptionid", "approximationid"} <= cmds
    cites = nodes(synth.root, "cite")
    assert [c["cmd"] for c in cites] == ["citep", "citet"]
    assert cites[0]["keys"] == ["Alpha2001", "Gamma1999", "Delta2010"]
    # a reference inside math (\text{... \eqref{...}} under an \underbrace)
    inner = [d for d in synth.parser.st.displays if d.get("label") == "eq:pair-b"][0]
    assert inner["refs"] == [{"cmd": "eqref", "target": "eq:one"}]


def test_references_resolve():
    from psgw_reader.tex.resolve import Resolver, resolve_tree
    ps, root = conv("\\section{S}\\label{sec:s}\n\\begin{equation}\\label{eq:a} x \\end{equation}\n"
                    "\\begin{assumption}{Box-1}{Name} Body. \\end{assumption}\n"
                    "See~\\eqref{eq:a}, \\ref{sec:s}, \\assumptionid{Box-1} and \\approximationid{Box-1}.")
    r = Resolver(ps.st.labels, ps.st.boxes, {})
    resolve_tree(root, ps.src, r)
    refs = {n["cmd"]: n for n in nodes(root, "ref")}
    assert refs["eqref"]["text"] == "(1.1)" and refs["eqref"]["ref_type"] == "equation"
    assert refs["ref"]["text"] == "1" and refs["ref"]["href"] == "#sec:s"
    assert refs["assumptionid"]["href"] == "#assumption.Box-1"
    # \approximationid on an assumption box dangles in the PDF: F4 fails
    assert len(r.failures) == 1 and "approximationid" in r.failures[0]


# -- 4.2 display math -----------------------------------------------------------------------

def test_display_math(synth):
    st = synth.parser.st
    lab = {k: v["number"] for k, v in st.labels.items()}
    assert lab["eq:one"] == "1.1"
    assert lab["eq:aligned"] == "1.2"                     # aligned in equation: one number
    assert lab["eq:group"] == "1.3"                       # subequations: the parent number
    assert lab["eq:group-x"] == "1.3a" and lab["eq:group-w"] == "1.3b"   # \notag row skipped
    assert lab["eq:pair"] == "1.4" and lab["eq:pair-a"] == "1.4a" and lab["eq:pair-b"] == "1.4b"
    envs = [d["env"] for d in st.displays]
    assert {"displaymath", "equation", "align"} <= set(envs)
    al = [d for d in st.displays if d["env"] == "align"][0]
    assert al["multiline"] and [r["number"] for r in al["rows"]] == ["1.3a", None, "1.3b"]
    eqa = [d for d in st.displays if d.get("label") == "eq:aligned"][0]
    assert "\\\\[4pt]" in eqa["tex"] and "cases" in eqa["tex"]
    assert len(nodes(synth.root, "subequations")) == 2


def test_label_on_unnumbered_line_is_an_error():
    with pytest.raises(TexError) as e:
        conv("$$ a \\label{eq:x} $$")
    assert e.value.check == "F3"


# -- 4.2 boxes ------------------------------------------------------------------------------

def test_boxes(synth):
    boxes = {b["id"]: b for b in nodes(synth.root, "box")}
    a, b = boxes["Synth-A"], boxes["Synth-B"]
    assert a["kind"] == "assumption" and b["kind"] == "approximation"
    assert "".join(n["text"] for n in a["name"]) == "A synthetic assumption"
    assert a["related"] and b["justification"] and b["bundles"]
    assert any(n.type == "display" for n in a.walk())


# -- 4.2 floats -----------------------------------------------------------------------------

def test_floats(synth):
    fl = {f["label"]: f for f in nodes(synth.root, "float")}
    assert fl["fig:square"]["number"] == "1" and fl["fig:square"]["floatcard"]
    assert fl["fig:square"]["placement"] == "H"
    assert fl["fig:line"]["sideways"] and fl["fig:line"]["number"] == "2"
    assert fl["tab:demo"]["kind"] == "table" and fl["tab:demo"]["number"] == "1"
    assert fl["fig:app"]["number"] == "B1"                # appendix numbering, reset per section
    bodies = nodes(synth.root, "figure_body")
    assert [b["source"] for b in bodies] == ["file", "inline", "file"]
    assert bodies[0]["path"] == "figures/square.tikz"
    assert bodies[1]["resize"] and bodies[1]["tikz"].startswith("\\begin{tikzpicture}")
    mb = [p for p in nodes(synth.root, "paragraph") if p.get("role") == "makebox"]
    assert mb and mb[0]["pos"] == "l"
    assert nodes(fl["fig:square"], "text")                # the caption is converted


# -- 4.2 tables -----------------------------------------------------------------------------

def test_tables(synth):
    tabs = [t for t in nodes(synth.root, "table") if not t.get("_synthetic")]
    demo, lt = tabs[0], tabs[-1]
    assert demo["env"] == "tabular" and lt["env"] == "longtable"
    assert [c["align"] for c in demo["columns"]] == ["left", "center", "right", "left"]
    assert demo["columns"][0]["width"] == "3cm" and demo["columns"][1].get("rule_right") == 1
    assert demo["arraystretch"] == 1.8 and demo["tabcolsep_pt"] == 4.0
    assert demo["size"] == "footnotesize"
    assert len(demo.children) == 3 and demo.children[0]["rule_below"]
    assert lt["head_rows"] == 1 and len(lt.children) == 3 and lt["arraystretch"] == 1.15
    # the macro defined in place (\twoline) expands to a nested tabular
    macros = nodes(demo, "macro")
    assert macros and macros[0]["name"] == "twoline"
    assert any(n.type == "table" for n in macros[0].walk())
    # an in-cell size switch holds to the end of the cell
    assert nodes(demo, "size")


def test_tables_render_through_table_stage(synth):
    from psgw_reader.emit import Emitter
    em = Emitter({}, {})
    demo = [t for t in nodes(synth.root, "table") if t["env"] == "tabular"][0]
    html = em.b_table(demo)
    assert 'data-rows="3" data-cols="4"' in html and "<table" in html


# -- 4.2 notes and tracked changes ------------------------------------------------------------

def test_notes(synth):
    kinds = [n["kind"] for n in nodes(synth.root, "note")]
    assert kinds == ["todo", "question", "toself", "question", "toself"]
    assert "An instruction for agents" not in text(synth.root)     # \toagent not rendered
    assert "a comment that is not rendered" not in text(synth.root)


def test_tracked_changes(synth):
    revs = nodes(synth.root, "revision")
    assert {(r["kind"], r["block"]) for r in revs} == {("add", False), ("remove", False),
                                                       ("add", True), ("remove", True)}
    # \add, \remove and \adds inside math are left to KaTeX's macro table
    pb = [d for d in synth.parser.st.displays if d.get("label") == "eq:pair-b"][0]
    assert "\\adds{n}" in pb["tex"] and "\\remove{j}" in pb["tex"]


# -- 4.2 macros -----------------------------------------------------------------------------

def test_macros_for_katex():
    from psgw_reader.mathrender import FIXED_MACROS, parse_macros
    m = parse_macros("\\newcommand{\\E}{\\mathrm{E}} % expected value\n"
                     "\\DeclareMathOperator*{\\argmin}{arg\\,min}\n"
                     "\\newcommand{\\B}[1]{\\mathbf{#1}}\n\\renewcommand{\\x}[1][a]{#1}")
    assert m["\\E"] == "\\mathrm{E}" and m["\\argmin"] == "\\operatorname*{arg\\,min}"
    assert m["\\B"] == "\\mathbf{#1}" and "\\x" not in m
    assert {"\\add", "\\remove", "\\adds"} <= set(FIXED_MACROS)


def test_document_macro_in_text():
    _, root = conv("\\newcommand{\\pair}[2]{#1 and #2}\nWe see \\pair{\\emph{x}}{$y$}.")
    m = nodes(root, "macro")[0]
    assert m.src is not None
    assert "".join(n["text"] for n in m.walk() if n.type == "text") == "x and "
    assert all(n.src is None for n in m.walk() if n is not m)     # expansion has no range
    assert nodes(m, "math")


def test_glossary_input_is_a_hook():
    _, root = conv("\\section{T}\n\\input{glossary.tex} % generated")
    assert nodes(root, "glossary")[0]["path"] == "glossary.tex"


# -- strictness (F2) and coverage (F1) ---------------------------------------------------------

def test_unknown_command_names_its_line():
    with pytest.raises(TexError) as e:
        conv("Fine.\n\nA \\frobnicate{x} here.")
    assert e.value.check == "F2" and e.value.line == 6 and "frobnicate" in str(e.value)


def test_unknown_environment():
    with pytest.raises(TexError) as e:
        conv("\\begin{verbatim}x\\end{verbatim}")
    assert e.value.check == "F2"


def test_unsupported_input():
    with pytest.raises(TexError):
        conv("\\input{chapter2.tex}")


def test_coverage(synth):
    cov = coverage(synth.parser, synth.root)
    assert cov["ok"] and cov["n_unclaimed"] == 0
    cats = cov["not_rendered"]
    assert set(cats) == {"comment", "toagent", "preamble", "layout"}
    # every token is claimed exactly once, and every claiming node is in the tree
    in_tree = {n.nid for n in synth.root.walk()}
    assert all(c is not None for c in synth.parser.cat)
    assert all(o is None or o.nid in in_tree for o in synth.parser.owner)


def test_source_ranges_nest(synth):
    for n in synth.root.walk():
        for c in n.children:
            if n.src and c.src:
                assert n.src[0] <= c.src[0] and c.src[1] <= n.src[1]
    src = synth.src
    one = [d for d in synth.parser.st.displays if d.get("label") == "eq:one"][0]
    assert src[one.src[0]:one.src[1]].startswith("\\begin{equation}")
    assert src[one.src[0]:one.src[1]].endswith("\\end{equation}")


def test_comment_eats_line_end():
    _, root = conv("word%\nword and a\n% full-line comment\nnext")
    assert text(root).rstrip() == "wordword and a next"
