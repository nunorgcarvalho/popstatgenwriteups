"""The whole pipeline on the synthetic fixture (LaTeX, F1-F5, KaTeX, emission), the page
contract of the emitted HTML (design 5.6), and, when present, the real document read by path."""

import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import REAL_TEX  # noqa: E402

from psgw_reader import build  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic.tex"
KATEX = build.READER_DIR / "node_modules" / "katex" / "package.json"

needs_tools = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("bibtex") and shutil.which("node")
         and KATEX.exists()),
    reason="pdflatex, bibtex, node and the pinned katex (npm ci) are needed")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    code, res = build.run(FIXTURE, out, write_site=True)
    return code, res, out


@needs_tools
def test_build_passes_f1_to_f5(site):
    code, res, out = site
    assert code == 0, res.checks
    assert [res.checks[c]["status"] for c in ("F1", "F2", "F3", "F4", "F5")] == ["pass"] * 5
    for f in ("index.html", "document.json", "build.json", "assets/katex.min.css",
              "assets/reader.css"):
        assert (out / f).exists(), f
    report = json.loads((out / "build.json").read_text())
    assert report["checks"]["F1"]["not_rendered"]["toagent"]["ranges"] == 1
    assert report["inputs"] and report["katex"]


@needs_tools
def test_page_contract(site):
    _, _, out = site
    h = (out / "index.html").read_text()
    # sections
    assert re.search(r'<section id="sec:math" data-type="section" data-number="1"[^>]*><h2>'
                     r'<span class="secnum">1</span>', h)
    assert 'id="sec-0.1.1"' in h                       # unlabeled section
    # paragraphs and continuations
    assert '<p class="cont">continued text after the display.</p>' in h
    # inline math and displays
    assert re.search(r'<span class="math" data-tex="\\E\[x\] = 0"><span class="katex">', h)
    assert re.search(r'<div class="display" id="eq:one" data-type="equation" data-number="1.1"', h)
    # each numbered line of a multi-line display carries its id around its tag
    assert re.search(r'<span class="enclosing eqnum" id="eq:group-x" data-type="equation" '
                     r'data-number="1.3a">', h)
    assert 'id="eq:group" data-type="equation" data-number="1.3"' in h
    # boxes
    assert re.search(r'<aside class="box assumption" id="assumption.Synth-A" data-type="box" '
                     r'data-box="Synth-A">', h)
    for part in ("box-head", "box-body", "box-related", "box-justification"):
        assert f'class="{part}"' in h
    # figures and tables
    assert re.search(r'<figure class="[^"]*" data-type="figure" id="fig:square" data-number="1">', h)
    assert re.search(r'<figure class="[^"]*" data-type="table" id="tab:demo" data-number="1">', h)
    assert "<figcaption>" in h
    # references, including one inside math, and citations
    assert ('<a class="ref" href="#eq:one" data-ref="eq:one" data-ref-type="equation">(1.1)</a>'
            in h)
    assert 'href="#assumption.Synth-A" data-ref="assumption.Synth-A" data-ref-type="box"' in h
    assert h.count('data-ref-type="cite"') >= 2
    assert '<ol class="bibliography">' in h and 'id="cite:Alpha2001"' in h
    # notes and tracked changes
    for s in ('<span class="note todo">', '<span class="note question">',
              '<span class="note toself">', '<ins class="rev">', '<del class="rev">',
              'class="rev rev-add"', 'class="rev rev-del"'):
        assert s in h, s
    # nothing the PDF does not show
    assert "An instruction for agents" not in h and "not rendered" not in h
    # ids are unique
    ids = re.findall(r'\sid="([^"]+)"', h)
    assert len(ids) == len(set(ids))
    # classic scripts only (design 2.3): no module scripts
    assert 'type="module"' not in h


def _tag_rows(display_html: str) -> tuple[list[str], dict[str, str]]:
    """Vertical offsets of the rows of the first column, and of each tag id, in KaTeX's HTML:
    KaTeX sets each column, and the tag column, as a vertical list of rows at given offsets."""
    seq = re.findall(r'class="(col-align-[lrc]|tag)"|top:(-?[\d.]+)em|\sid="([^"]+)"',
                     display_html)
    rows, tags, where, last_top = [], {}, None, None
    for cls, top, idv in seq:
        if cls:
            where = "first" if (where is None and cls.startswith("col")) else (
                "tag" if cls == "tag" else "other")
        elif top:
            last_top = top
            if where == "first":
                rows.append(top)
        elif idv and where == "tag":
            tags[idv] = last_top
    return rows, tags


@needs_tools
def test_align_numbers_sit_on_their_rows(site):
    _, _, out = site
    h = (out / "index.html").read_text()
    i = h.find('data-group="1.3"')
    block = h[i:h.find("</div>", i)]
    rows, tags = _tag_rows(block)
    assert len(rows) == 3
    assert tags == {"eq:group-x": rows[0], "eq:group-w": rows[2]}


@needs_tools
def test_check_writes_no_site(tmp_path):
    code, res = build.run(FIXTURE, tmp_path, write_site=False)
    assert code == 0 and not (tmp_path / "index.html").exists()


@needs_tools
def test_unknown_construct_stops_the_build(tmp_path):
    bad = tmp_path / "w" / "bad.tex"
    bad.parent.mkdir()
    bad.write_text("\\documentclass{article}\n\\begin{document}\nA \\textsc{small caps}.\n"
                   "\\end{document}\n")
    code, res = build.run(bad, tmp_path / "out", write_site=True)
    assert code == 1 and res.checks["F2"]["status"] == "fail"
    assert "bad.tex:3:" in res.checks["F2"]["detail"]
    assert not (tmp_path / "out" / "index.html").exists()


@needs_tools
@pytest.mark.skipif(not REAL_TEX.exists(), reason="the real document is absent")
def test_real_document_check(tmp_path):
    code, res = build.run(REAL_TEX, tmp_path, write_site=False, fresh=True)
    assert code == 0, {k: v for k, v in res.checks.items() if v["status"] != "pass"}
    rows = [[r["number"] for r in d["rows"]] for d in res.report["multiline_displays"]]
    assert ["1.7a", "1.7b"] in rows and ["1.33a", "1.33b"] in rows


def test_short_math_keeps_its_punctuation():
    """A short formula stays on one line with the punctuation right after it and an opening
    bracket right before it (TeX never breaks there); a long one keeps its break points."""
    from psgw_reader.emit import Emitter
    from psgw_reader.tex.ir import Node

    base = '<span class="base">x</span>'
    short, long_ = Node("math", tex="a"), Node("math", tex="a=b+c")
    em = Emitter({short.nid: base, long_.nid: base * 3}, {})
    h = em.inline([Node("text", text="see ("), short, Node("text", text="), and so on")])
    assert h == ('see <span class="mglue">(<span class="math" data-tex="a">' + base
                 + '</span>),</span> and so on')
    h = em.inline([Node("text", text="so "), long_, Node("text", text=".")])
    assert 'mglue' not in h and h.endswith('</span>.')
