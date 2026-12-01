import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import REAL_TEX, have_latex, make_writeup  # noqa: E402

from psgw_reader import figures as F  # noqa: E402


@pytest.fixture()
def writeup(tmp_path):
    return make_writeup(tmp_path)


def test_preamble_from_document(writeup):
    pre = F.Preamble.from_document(writeup)
    assert pre.font_size == "11pt"
    assert [n for _, n in pre.packages] == ["config", "macros"]
    assert pre.input_dirs[0] == (writeup.parent.parent / "tex").resolve()
    src = pre.source_for("\\begin{tikzpicture}\\end{tikzpicture}")
    assert src.startswith("\\documentclass[11pt,border=2pt]{standalone}")
    assert "\\usepackage{config}" in src


def test_find_figures(writeup):
    specs = F.find_figures(writeup.read_text(), writeup.parent)
    assert [(s.key, s.index, s.count) for s in specs] == [
        ("fig:one", 0, 1),
        ("fig:two", 0, 1),
        ("fig:unlabeled-1", 0, 2),
        ("fig:unlabeled-1", 1, 2),
    ]
    one, two, three_a, three_b = specs
    assert one.origin == "figures/a.tikz" and "synthblue" in one.tikz
    assert two.origin == "inline" and two.fit_width and two.sideways
    assert not one.fit_width and not one.sideways
    # The commented-out picture is ignored; source ranges point at the real text.
    text = writeup.read_text()
    for s in specs:
        a, b = s.src
        assert text[a:b].startswith(("\\input", "\\begin{tikzpicture}"))
    assert [s.name for s in specs] == ["fig.one", "fig.two", "fig.unlabeled-1-1", "fig.unlabeled-1-2"]


def test_picture_outside_figure(tmp_path):
    (tmp_path / "x.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\n\\begin{tikzpicture}\\draw (0,0)--(1,0);\\end{tikzpicture}\n\\end{document}\n"
    )
    specs = F.find_figures((tmp_path / "x.tex").read_text(), tmp_path)
    assert [s.key for s in specs] == ["fig:unlabeled-1"]


def test_name_is_url_safe():
    s = F.FigureSpec("fig:a b/c", 0, 1, "", "inline")
    assert ":" not in s.name and "/" not in s.name and " " not in s.name


def test_prefix_ids_and_size():
    svg = '<svg width="10pt" height="20pt"><g id="a"/><use xlink:href="#a"/><g clip-path="url(#a)"/></svg>'
    out = F.prefix_svg_ids(svg, "p")
    assert 'id="p-a"' in out and 'href="#p-a"' in out and "url(#p-a)" in out
    assert F.svg_size(svg) == (10.0, 20.0)


def test_specs_from_tree(writeup):
    tree = {
        "type": "document", "src": [0, 9],
        "children": [
            {"type": "section", "children": [
                {"type": "float", "kind": "figure", "label": "fig:one", "sideways": False, "src": [0, 1], "children": [
                    {"type": "figure_body", "source": "file", "path": "figures/a.tikz", "src": [3, 9]}]},
                {"type": "float", "kind": "table", "label": "tab:x", "children": []},
                {"type": "float", "kind": "figure", "label": None, "sideways": True, "children": [
                    {"type": "figure_body", "source": "inline", "resize": True,
                     "tikz": "\\begin{tikzpicture}\\end{tikzpicture}"}]},
            ]},
        ],
    }
    specs = F.specs_from_tree(tree, writeup.parent)
    assert [(s.key, s.origin, s.fit_width, s.sideways) for s in specs] == [
        ("fig:one", "figures/a.tikz", False, False),
        ("fig:unlabeled-1", "inline", True, True),
    ]
    assert specs[0].src == (3, 9) and "synthblue" in specs[0].tikz


needs_latex = pytest.mark.skipif(not have_latex, reason="pdflatex and pdftocairo are required")


@needs_latex
def test_compile_cache_and_invalidation(writeup, tmp_path):
    pre = F.Preamble.from_document(writeup)
    specs = F.find_figures(writeup.read_text(), writeup.parent)
    stage = F.FigureStage(pre, tmp_path / "cache")
    out = tmp_path / "out"
    first = stage.render_all(specs, out)
    assert len(first) == 4 and not any(r.cached for r in first)
    for r in first:
        svg = (out / "figures" / f"{r.spec.name}.svg").read_text()
        assert svg.startswith("<?xml") and "<svg" in svg
        assert 1 < r.width_pt < 500 and 1 < r.height_pt < 500
        assert f'id="f{r.digest[:8]}-' in svg  # ids are prefixed
    # The label in the first picture uses a macro from the synthetic macros.sty, so a successful
    # compile shows the preamble was loaded.
    second = F.FigureStage(pre, tmp_path / "cache").render_all(specs, out)
    assert all(r.cached for r in second)
    assert [r.digest for r in second] == [r.digest for r in first]
    rep = F.stage_report(second)
    assert rep["compiled"] == 0 and rep["cached"] == 4
    # Changing a package the preamble loads changes the key.
    (writeup.parent.parent / "tex" / "macros.sty").write_text("\\newcommand{\\VA}{W}\n")
    third = F.FigureStage(pre, tmp_path / "cache").render_all(specs[:1], out)
    assert not third[0].cached
    # Byte-identical output for identical input (no timestamps in the SVG).
    again = F.FigureStage(pre, tmp_path / "cache2").render_all(specs[:1], out)
    assert again[0].svg.read_bytes() == third[0].svg.read_bytes()


@needs_latex
def test_bad_picture_fails_loudly(writeup, tmp_path):
    pre = F.Preamble.from_document(writeup)
    bad = F.FigureSpec("fig:bad", 0, 1, "\\begin{tikzpicture}\\undefinedmacro\\end{tikzpicture}", "inline")
    with pytest.raises(F.FigureError) as e:
        F.FigureStage(pre, tmp_path / "c").render(bad)
    assert "fig:bad" in str(e.value) and "Undefined control sequence" in str(e.value)


def test_figure_body_html():
    spec = F.FigureSpec("fig:a", 0, 1, "", "inline", None, True, True)
    r = F.FigureResult(spec, Path("x.svg"), 100.0, 50.5, "d" * 64, False)
    html = F.figure_body_html([r])
    assert 'src="figures/fig.a.svg"' in html and 'data-w="100"' in html and 'data-h="50.5"' in html
    assert 'data-fit="width"' in html and 'data-sideways="1"' in html and 'alt=""' in html


@pytest.mark.skipif(not REAL_TEX.is_file() or not have_latex, reason="the real document or LaTeX is absent")
def test_real_document_figures(tmp_path):
    """T2 acceptance: all eleven pictures give an SVG of sane size, and a second build is all cache hits."""
    text = REAL_TEX.read_text()
    specs = F.find_figures(text, REAL_TEX.parent)
    assert len(specs) == 11
    assert len({s.name for s in specs}) == 11
    pre = F.Preamble.from_document(REAL_TEX, text)
    out = tmp_path / "out"
    first = F.FigureStage(pre, tmp_path / "cache").render_all(specs, out)
    assert [r.cached for r in first] == [False] * 11
    for r in first:
        f = out / "figures" / f"{r.spec.name}.svg"
        assert f.stat().st_size > 2000, r.spec.name
        assert 40 < r.width_pt < 1000 and 30 < r.height_pt < 1000, (r.spec.name, r.width_pt, r.height_pt)
        assert f.read_text().count("<path") > 5
    second = F.FigureStage(pre, tmp_path / "cache").render_all(specs, out)
    assert [r.cached for r in second] == [True] * 11
