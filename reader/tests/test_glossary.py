"""The glossary layer (design 6, task T5) on synthetic fixtures: the index-letter tables, the
symbol matcher and its wrapping, terms in prose, the data file and the appendix, check F7, and a
small writeup built end to end. The real document is read by path only, and skipped if absent."""

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import REAL_TEX, make_writeup  # noqa: E402

from psgw_reader import build, glossary, mathrender  # noqa: E402
from psgw_reader.emit import Emitter  # noqa: E402
from psgw_reader.tex.ir import Node  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "glossary.yaml"
KATEX = build.READER_DIR / "node_modules" / "katex" / "package.json"
PLAYWRIGHT = build.READER_DIR / "node_modules" / "playwright" / "package.json"
CHROMIUM = list((Path.home() / ".cache" / "ms-playwright").glob("chromium-*"))

needs_katex = pytest.mark.skipif(not (shutil.which("node") and KATEX.exists()),
                                 reason="node and the pinned katex (npm ci) are needed")
needs_browser = pytest.mark.skipif(not (shutil.which("node") and PLAYWRIGHT.exists() and CHROMIUM),
                                   reason="playwright and its cached Chromium are needed")
needs_latex = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("bibtex") and shutil.which("node")
         and KATEX.exists()), reason="pdflatex, bibtex, node and katex are needed")

MACROS = {
    "\\Mu": "\\overleftrightarrow{\\mathcal{M}}",
    "\\mut": "\\mu^{(t)}",
    "\\VAt": "V_A^{(t)}",
    "\\E": "\\mathrm{E}",
    "\\Var": "\\mathrm{Var}",
    "\\T": "^\\intercal",
    "\\B": "\\mathbf{#1}",
}


@pytest.fixture(scope="module")
def gl():
    return glossary.load(FIXTURE)


@pytest.fixture
def m(gl):
    return glossary.SymbolMatcher(gl, MACROS)


def wrapped(m, tex):
    """{entry id: [wrapped source, ...]} for a formula."""
    out = {}
    for eid, src in re.findall(r"\\htmlData\{gloss=([a-z0-9-]+)\}\{((?:[^{}]|\{[^{}]*\}|"
                               r"\{(?:[^{}]|\{[^{}]*\})*\})*)\}", m.wrap(tex)):
        out.setdefault(eid, []).append(src)
    return out


# -- G1 ---------------------------------------------------------------------------------------

def test_index_letter_tables(gl):
    assert gl.placeholders["i"] == "individual" and gl.placeholders["t"] == "generation"
    assert gl.letters_of("individual") == {"i", "j", "m", "p", "o"}
    assert gl.letters_of("origin") == {"u", "v", "m", "p"}
    # the schema's own validation ran (make_glossary.py) and found the fixture's one deliberate
    # slip, a related id that does not exist
    assert gl.errors == ["entry genotype: related id 'missing-id' does not exist"]


def test_make_glossary_validates_the_tables():
    mod = glossary._make_glossary_module(build.REPO_DIR / "x")
    if mod is None:
        pytest.skip("scripts/make_glossary.py not found")
    errors: list[str] = []
    mod.check_index_letters({"placeholders": {"ij": "individual", "k": "variant"},
                             "literals": {"parent": ["m"], "variant": ["kk"]}}, errors)
    assert len(errors) == 3, errors
    errors = []
    mod.check_index_letters({"placeholders": {"i": "individual"},
                             "literals": {"individual": ["m", "p"]}}, errors)
    assert errors == []


# -- the matcher ------------------------------------------------------------------------------

def test_placeholders_and_literals(m):
    # x^{(u)}_{ik} matches x^{(m)}_{pl}: an origin literal, an individual literal, a variant
    assert wrapped(m, "x^{(m)}_{pl}") == {"centered-allele": ["x^{(m)}_{pl}"]}
    # script order does not matter
    assert wrapped(m, "x_{jk}^{(v)}") == {"centered-allele": ["x_{jk}^{(v)}"]}
    # a parent written as m(i) is an individual
    assert wrapped(m, "x_{m(i),k}") == {"centered-genotype": ["x_{m(i),k}"]}
    # primed indices are indices of the same type
    assert wrapped(m, "\\beta_{k'}") == {"effect-size": ["\\beta_{k'}"]}
    # a letter that is no index of the type does not match
    assert wrapped(m, "x_{ab}") == {}


def test_templates_are_matched_whole(m):
    assert wrapped(m, "f_g(x) + f_i") == {"genetic-function": ["f_g"], "inbreeding": ["f_i"]}
    assert wrapped(m, "\\mathbf{e} + e_i + e") == {"environment": ["\\mathbf{e}"],
                                                   "environmental-value": ["e_i", "e"]}
    # f_{ik} is neither f_i nor f_g
    assert wrapped(m, "f_{ik}") == {}


def test_maternal_and_paternal_letters(m):
    w = wrapped(m, "p_k + x^{(p)}_{ik} + p(i) + p")
    assert w["allele-frequency"] == ["p_k"]
    assert w["centered-allele"] == ["x^{(p)}_{ik}"]
    assert w["parents"] == ["p"]           # the head of p(i); its argument stays the document's
    assert "p" in m.unmatched              # a bare p is left alone and reported
    assert wrapped(m, "m") == {}            # a mate, or the maternal origin: never guessed


def test_function_notation(m):
    assert wrapped(m, "u(j)") == {"parents": ["u"]}
    assert wrapped(m, "u") == {"origin-indices": ["u"]}
    assert wrapped(m, "\\big|\\Mu(i,j)\\big|") == {"mating-chain": ["\\Mu"]}
    assert wrapped(m, "\\Mu(D,F)") == {"mating-chain": ["\\Mu"]}   # by the form without arguments
    assert wrapped(m, "\\mu + \\mut") == {"copath": ["\\mu", "\\mut"]}
    rep = m.report()
    assert any(r["atom"] == "u(j)" and r["chosen"] == "parents"
               for r in rep["resolved_by_specificity"])


def test_specificity_and_ambiguity(m):
    assert wrapped(m, "D^{(t)}_{k/k}") == {"hwd": ["D^{(t)}_{k/k}"]}
    assert wrapped(m, "D^{(t)}_{k/l}") == {"nongametic": ["D^{(t)}_{k/l}"]}
    assert wrapped(m, "D^{(t+1)}_{l/l}") == {"hwd": ["D^{(t+1)}_{l/l}"]}
    # two entries match equally: the symbol is left alone and reported
    assert wrapped(m, "Q_i") == {}
    amb = m.report()["ambiguous"]
    assert [sorted(c["entry"] for c in a["candidates"]) for a in amb] == [["twin-a", "twin-b"]]


def test_generations_powers_and_macros(m):
    assert wrapped(m, "u_{t_i} u_{\\hat{t}_{ij}+1}") == {"state-vector": ["u_{t_i}",
                                                                          "u_{\\hat{t}_{ij}+1}"]}
    assert wrapped(m, "\\beta_k^2") == {"effect-size": ["\\beta_k^2"]}
    assert m.report()["matched_without_power"][0]["chosen"] == "effect-size"
    # a macro and its expansion are the same symbol
    assert wrapped(m, "\\VAt + V_A^{(t)} + V_A") == {"additive-variance": ["\\VAt", "V_A^{(t)}",
                                                                           "V_A"]}
    # a script macro (\T) belongs to the symbol it follows
    assert wrapped(m, "G_{ik}\\T") == {"genotype": ["G_{ik}\\T"]}


def test_what_is_never_searched(m):
    tex = ("\\begin{aligned} y \\;&=\\; \\text{for all k} \\\\[4pt] \\end{aligned}"
           " \\tag*{\\htmlId{eq:x}{\\text{(1.1)}}} \\href{#eq:x}{\\text{(1.1)}}")
    w = m.wrap(tex)
    assert "[4pt]" in w and "\\text{for all k}" in w and "{aligned}" in w and "gloss=" not in w
    assert "gloss" not in w.split("\\tag*")[1]
    # bare index letters in scripts are not wrapped; other symbols in scripts are
    assert wrapped(m, "\\sum_{k=1}^{e} x_{ik}") == {"environmental-value": ["e"],
                                                   "centered-genotype": ["x_{ik}"]}
    # relations are not templates, conventions are not matched, and both are reported
    rep = m.report()
    assert [t["entry"] for t in rep["not_templates"]] == ["edge"]
    assert [x["entry"] for x in rep["excluded"]] == ["hat"]
    assert wrapped(m, "\\widehat{x}_{ik}") == {}


def test_report_lists_templates_without_formulas(m):
    m.wrap("G_{ik}")
    rep = m.report()
    assert {"entry": "genotype", "template": "G_{ik}"} not in rep["templates_without_match"]
    assert {"entry": "environment", "template": "\\mathbf{e}"} in rep["templates_without_match"]
    assert "environment" in rep["entries_without_match"]


@needs_katex
def test_wrapped_formulas_typeset(m):
    texs = ["x^{(m)}_{pl} + \\beta_k^2 \\;=\\; \\frac1M \\sum_k p_k", "\\big|\\Mu(i,j)\\big| - 1",
            "\\begin{aligned} f_i &= 2 x_{m(i),k} \\\\[4pt] &= e_i \\end{aligned}"]
    items = [{"id": str(k), "tex": m.wrap(t), "display": True} for k, t in enumerate(texs)]
    res = mathrender.render_items(items, MACROS)
    assert all("html" in r for r in res["results"]), res["results"]
    assert 'data-gloss="centered-allele"' in res["results"][0]["html"]


# -- terms ------------------------------------------------------------------------------------

def _doc():
    t = lambda s: Node("text", text=s)  # noqa: E731
    para = Node("paragraph", [
        t("The "), Node("strong", [t("genotype")]), t(" is defined here. Genotypes of a mate "
                                                       "and random-mating Mates. "),
        Node("math", tex="G_{ik}"),
        t(" a mating chain, \\emph is plain, an inbreeding coefficient."),
        Node("note", [t("a genotype in a note")], kind="todo"),
    ])
    sec = Node("section", [para, Node("paragraph", [Node("emph", [t("mating chains")])])],
               level=1, number="1", title=[t("Genotype")])
    return Node("document", [sec]), para, sec


def test_terms_in_prose(gl):
    root, para, sec = _doc()
    rep = glossary.TermMatcher(gl).run(root)
    assert para.children[1]["gloss_home"] == "genotype"
    assert sec.children[1].children[0]["gloss_home"] == "mating-chain"   # emphasis, plural
    marked = [(para.children[2]["text"][a:b], e) for a, b, e in para.children[2]["terms"]]
    assert marked == [("Genotypes", "genotype"), ("mate", "mate"),
                      ("random-mating", "random-mating"), ("Mates", "mate")]
    marked = [(para.children[4]["text"][a:b], e) for a, b, e in para.children[4]["terms"]]
    assert marked == [("mating chain", "mating-chain"), ("inbreeding coefficient", "inbreeding")]
    assert "terms" not in sec["title"][0].attrs                       # headings are not marked
    assert "terms" not in para.children[5].children[0].attrs          # nor the author's notes
    assert rep.home_missing == ["centered-allele", "mate"]
    html = Emitter({}, {}).inline(para.children)
    assert '<span class="term home" data-gloss="genotype"><strong>genotype</strong></span>' in html
    assert '<span class="term" data-gloss="mate">Mates</span>' in html


# -- the data file and the appendix -----------------------------------------------------------

def test_data_file_and_appendix(gl, m):
    labels = {"eq:one": {"number": "1.1", "type": "equation"}}
    page = glossary.GlossaryPage(gl, m, labels, {"assumption.Toy"})
    page.collect()
    page.fill({k: f"<i>{v['tex']}</i>" for k, v in page.math_items.items()})
    js = page.data_js({"genotype"}, {"eq:one"})
    assert js.startswith('reader.register("glossary", ')
    data = json.loads(js[len('reader.register("glossary", '):-3])
    assert data["schema"] == "psgw.reader_glossary/1"
    assert data["order"][0] == "genotype" and len(data["entries"]) == len(gl.entries)
    g = data["entries"]["genotype"]
    assert g["related"] == ["centered-allele"]          # ids that do not exist are dropped
    assert g["home"] is None                            # the bold term is the home
    assert data["entries"]["centered-allele"]["draft"] is True
    # math in a definition is live: its symbols carry their entries
    assert "gloss=centered-allele" in data["entries"]["centered-allele"]["definition"]
    assert data["entries"]["inbreeding"]["domain"] == \
        '<span class="math" data-tex="[0,1]"><i>[0,1]</i></span>'
    app = page.appendix_html()
    assert app.count('<table class="glossary-table">') == 5
    assert '<tr id="gloss:genotype">' in app
    assert ('Eq.\u00a0<a class="ref" href="#eq:one" data-ref="eq:one" data-ref-type="equation">'
            '(1.1)</a>') in app
    assert '<strong>genotype</strong>' in app and '<em>centered allele</em><sup class="g-dagger">' in app
    assert 'href="#assumption.Toy"' in app


# -- F7 ---------------------------------------------------------------------------------------

@needs_browser
def test_f7_measures_layout(tmp_path):
    items = [{"id": "a", "tex": "x + y", "display": False},
             {"id": "b", "tex": "{\\mathord{\\htmlData{gloss=x}{x}}} + y", "display": False},
             {"id": "c", "tex": "x + y + z", "display": False}]
    r = {x["id"]: x["html"] for x in mathrender.render_items(items, {})["results"]}
    css = build.KATEX_DIST / "katex.min.css"
    ok = glossary.check_f7([("1", "", r["a"], r["b"])], tmp_path / "ok", css)
    assert ok["over"] == [] and ok["max_width_diff_px"] <= 0.5
    bad = glossary.check_f7([("2", "", r["a"], r["c"])], tmp_path / "bad", css)
    assert [o["formula"] for o in bad["over"]] == ["2"]


# -- end to end -------------------------------------------------------------------------------

SYNTH_DOC = r"""\documentclass{article}
\makeatletter
\def\input@path{{../tex/}}
\makeatother
\usepackage{config}
\usepackage{macros}
\begin{document}
\section{Genotypes}\label{sec:geno}
The \textbf{genotype} of individual $i$ at variant $k$ is
\begin{equation}\label{eq:geno}
    G_{ik} \;=\; x^{(m)}_{ik} + x^{(p)}_{ik} + \beta_k^2 .
\end{equation}
Genotypes of a mate.
\section{Terminology}\label{app:terms}
\input{glossary.tex}
\end{document}
"""


@needs_latex
def test_build_with_a_glossary(tmp_path):
    doc = make_writeup(tmp_path / "repo")
    doc.write_text(SYNTH_DOC)
    (doc.parent / "glossary.tex").write_text("Tables generated from glossary.yaml.\n")
    shutil.copy(FIXTURE, doc.parent / "glossary.yaml")
    out = tmp_path / "site"
    code, res = build.run(doc, out, write_site=True)
    assert code == 0, (res.checks, res.warnings)
    if PLAYWRIGHT.exists() and CHROMIUM:
        assert res.checks["F7"]["status"] == "pass", res.checks["F7"]
    page = (out / "index.html").read_text()
    head = page.split("</head>")[0]
    assert head.index("assets/state.js") < head.index("data/glossary.js")
    assert 'data-gloss="genotype"' in page and 'data-gloss="centered-allele"' in page
    assert '<span class="term home" data-gloss="genotype"><strong>genotype</strong></span>' in page
    assert '<tr id="gloss:genotype">' in page
    assert (out / "data" / "glossary.js").read_text().startswith('reader.register("glossary"')
    report = json.loads((out / "build.json").read_text())["glossary"]
    assert report["entries"] == len(glossary.load(FIXTURE).entries)
    assert report["symbols"]["wrapped"] >= 4 and report["terms"]["homes"] >= 1


# -- the real document, read by path ----------------------------------------------------------

@pytest.mark.skipif(not (REAL_TEX.exists() and (REAL_TEX.parent / "glossary.yaml").exists()),
                    reason="the real document and its glossary are absent")
def test_real_glossary_templates():
    gl = glossary.load(REAL_TEX.parent / "glossary.yaml")
    assert not gl.errors, gl.errors
    macros = mathrender.collect_macros(sorted((build.REPO_DIR / "tex").glob("*.sty")),
                                       REAL_TEX.read_text())
    m = glossary.SymbolMatcher(gl, macros)
    # every symbol and form is a template, a reported non-template, or a reported exclusion
    n_forms = sum(len(([e["symbol"]] if e.get("symbol") else []) + (e.get("forms") or []))
                  for e in gl.entries if e["kind"] not in glossary.EXCLUDED_KINDS)
    assert len({(t.entry, t.source) for t in m.templates}) + len(m.not_templates) >= n_forms
