import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import REAL_TEX  # noqa: E402

from psgw_reader import tables as T  # noqa: E402
from psgw_reader._texscan import blank_comments  # noqa: E402


def test_colspec_basic():
    cols = T.parse_colspec("l|c r")
    assert [c.align for c in cols] == ["l", "c", "r"]
    assert [c.bar_left for c in cols] == [0, 1, 0]


def test_colspec_p_widths_are_relative():
    cols = T.parse_colspec(r">{\raggedright\arraybackslash}p{3.0cm} l p{0.5\linewidth}", textwidth_cm=15.0)
    assert cols[0].align == "p" and cols[0].text_align == "l"
    assert cols[0].width_frac == pytest.approx(0.2)
    assert cols[1].width_frac is None
    assert cols[2].width_frac == pytest.approx(0.5) and cols[2].text_align == "j"


def test_colspec_repeat_trim_and_bars():
    cols = T.parse_colspec(r"@{}c|*{3}{>{\centering\arraybackslash}p{2cm}}|r@{}")
    assert [c.align for c in cols] == ["c", "p", "p", "p", "r"]
    assert cols[0].trim_left and cols[-1].trim_right
    assert cols[1].bar_left == 1 and cols[-1].bar_left == 1
    assert all(c.text_align == "c" for c in cols[1:4])


def test_colspec_rejects_the_unknown():
    for bad in ["X", "l@{ and }r", r">{\color{red}}l", "<{x}l"]:
        with pytest.raises(T.TableError):
            T.parse_colspec(bad)


BODY = r"""
  A & $x$ & B \\
  \hline
  % a comment with & and \\ in it
  C & \begin{aligned}[c] a &= b \\[-2pt] c &= d \end{aligned} & {D \\ E} \\[4pt]
  \multicolumn{2}{c}{wide} & F \\
  \hline
"""


def test_parse_table_rows_cells_and_rules():
    t = T.parse_table(BODY, "lcl")
    assert t.n_rows == 3 and t.n_cols == 3
    assert [[c.tex for c in r.cells][0] for r in t.rows] == ["A", "C", r"\multicolumn" and "wide"]
    assert [r.rules_above for r in t.rows] == [0, 1, 0]
    assert t.rows[-1].rule_below == 1
    # The alignment environment and the braced group each stay inside one cell.
    assert t.rows[1].cells[1].tex.startswith(r"\begin{aligned}") and r"\\[-2pt]" in t.rows[1].cells[1].tex
    assert t.rows[1].cells[2].tex == r"{D \\ E}"
    # multicolumn: span and its own spec
    mc = t.rows[2].cells[0]
    assert mc.span == 2 and mc.column.align == "c" and sum(c.span for c in t.rows[2].cells) == 3


def test_cell_source_ranges_point_at_the_text():
    t = T.parse_table(BODY, "lcl", base=1000)
    for r in t.rows:
        for c in r.cells:
            a, b = c.src
            assert BODY[a - 1000 : b - 1000] == c.tex


def test_longtable_head_blocks():
    body = r"""
      \textbf{Term} & \textbf{Meaning} \\
      \hline
      \endfirsthead
      \textbf{Term} & \textbf{Meaning (cont.)} \\
      \hline
      \endhead
      \multicolumn{2}{r}{continued on the next page} \\
      \endfoot
      \hline
      \endlastfoot
      a & b \\
      c & d \\
      e & f \\
    """
    t = T.parse_table(body, "ll", env="longtable")
    assert [c.tex for c in t.head[0].cells] == [r"\textbf{Term}", r"\textbf{Meaning}"]  # the first head, once
    assert [r.cells[0].tex for r in t.body] == ["a", "c", "e"]
    assert t.head[0].rule_below == 1
    assert t.body[0].rules_above == 0  # the \\hline before \\endlastfoot belongs to the foot


def test_too_many_cells_is_an_error():
    with pytest.raises(T.TableError, match="more cells|columns"):
        T.parse_table("a & b & c \\\\", "ll")


DOC = r"""
\begin{document}
\begin{table}[H]
  \begin{floatcard}
  \renewcommand{\arraystretch}{1.8}
  \setlength{\tabcolsep}{4pt}
  \footnotesize
  \newcommand{\twoline}[3]{{\renewcommand{\arraystretch}{1.2}\begin{tabular}[#1]{@{}c@{}}#2\\ #3\end{tabular}}}
  \begin{tabular}{l c}
    H1 & \twoline{b}{x}{y} \\
    \hline
    v & w \\
  \end{tabular}
  \caption{A table.}\label{tab:one}
  \end{floatcard}
\end{table}
% \begin{tabular}{l} commented & out \\ \end{tabular}
\begingroup
\small
\begin{longtable}{p{4cm} l}
  \textbf{T} & \textbf{M} \\ \hline \endhead
  a & b \\
\end{longtable}
\endgroup
\begin{longtable}{ll}
  later & one \\
\end{longtable}
\end{document}
"""


def test_find_tables_in_a_document():
    ts = T.find_tables(DOC)
    assert [(t.env, t.label, t.n_rows, t.n_cols) for t in ts] == [
        ("tabular", "tab:one", 2, 2),
        ("longtable", None, 2, 2),
        ("longtable", None, 1, 2),
    ]
    one = ts[0]
    assert (one.arraystretch, one.tabcolsep_pt, one.size) == (1.8, 4.0, "footnotesize")
    assert len(one.macros) == 1 and one.macros[0].startswith(r"\newcommand{\twoline}")
    assert one.rows[0].cells[1].tex == r"\twoline{b}{x}{y}"  # the macro call stays in its cell
    assert (ts[1].size, ts[1].arraystretch) == ("small", None)
    assert ts[2].size is None  # the \small group was closed before this table
    assert DOC[ts[0].src[0] : ts[0].src[1]].startswith(r"\begin{tabular}")


def test_table_html():
    t = T.find_tables(DOC)[0]
    h = T.table_html(t, render_cell=lambda tex, src: f"[{tex}]")
    assert h.startswith('<table class="rc-table rc-size-footnotesize" data-env="tabular" data-rows="2" data-cols="2"')
    assert "--rc-arraystretch:1.8" in h and "--rc-tabcolsep:4pt" in h
    assert '<tr class="rc-rule-above">' in h and "[v]" in h
    lt = T.table_html(T.find_tables(DOC)[1])
    assert "<thead>" in lt and '<th class="rc-j" scope="col">\\textbf{T}</th>' in lt
    assert '<col style="width:25.1%;--tw:25.1">' in lt


def test_html_escapes_by_default():
    t = T.parse_table("a<b & c>d \\\\", "ll")
    assert "a&lt;b" in T.table_html(t)


# ----------------------------------------------------------------------------
# The real document, read by path; skipped when absent
# ----------------------------------------------------------------------------

real = pytest.mark.skipif(not REAL_TEX.is_file(), reason="the real document is absent")


def _naive_row_counts(text):
    """Independent route: regex, no depth scanner. Rows are the \\\\ outside alignment environments."""
    counts = []
    for m in re.finditer(r"\\begin\{(tabular|longtable)\}(.*?)\\end\{\1\}", blank_comments(text), re.S):
        body = re.sub(r"\\begin\{aligned\}.*?\\end\{aligned\}", "", m.group(2), flags=re.S)
        counts.append(body.count("\\\\"))
    return counts


@real
@pytest.mark.parametrize("name", ["relative_covariance.tex", "glossary.tex"])
def test_real_tables_have_the_sources_rows_and_columns(name):
    path = REAL_TEX.parent / name
    if not path.is_file():
        pytest.skip(f"{name} is absent")
    text = path.read_text()
    tables = T.find_tables(text)
    naive = _naive_row_counts(text)
    if name == "relative_covariance.tex":
        # The first regex hit is the nested tabular inside the \twoline definition: a macro, not a table.
        assert len(tables) == 9 and naive[0] == 1 and len(naive) == 10
        naive = naive[1:]
        assert [t.env for t in tables] == ["tabular"] * 5 + ["longtable"] * 4
        assert [t.label for t in tables[:5]] == ["tab:ibd-one-gen", "tab:info-categories", "tab:info-flow", "tab:am-relatives-gen1", "tab:am-recursion"]
        assert [t.n_cols for t in tables] == [5, 4, 6, 4, 5, 3, 3, 3, 3]
    else:
        assert len(tables) == 8 and all(t.n_cols == 4 for t in tables)
    assert [t.n_rows for t in tables] == naive
    for t in tables:
        for r in t.rows:
            assert sum(c.span for c in r.cells) == t.n_cols  # every row fills the grid
        html_ = T.table_html(t)
        assert html_.count("<tr") == t.n_rows


def test_table_from_the_converters_tree_shape():
    """A hand-made node in the shape of the converter's ``table`` node (design 4.3)."""
    cell = lambda t: {"type": "cell", "src": [1, 2], "children": [{"type": "text", "text": t}]}
    node = {
        "type": "table", "env": "longtable", "size": "footnotesize", "arraystretch": 1.2, "head_rows": 1,
        "columns": [
            {"align": "left", "width": "3.0cm", "rule_left": 0, "pre": "\\raggedright\\arraybackslash"},
            {"align": "left", "width": None, "rule_left": 0, "rule_right": 1},
            {"align": "center", "width": None, "rule_left": 0, "rule_right": 1},
        ],
        "children": [
            {"type": "row", "rule_above": False, "rule_below": True, "children": [cell("H1"), cell("H2"), cell("H3")]},
            {"type": "row", "rule_above": False, "rule_below": False, "children": [cell("a"), cell("b"), cell("c")]},
        ],
    }
    t = T.table_from_node(node)
    assert (t.n_rows, t.n_cols, len(t.head)) == (2, 3, 1)
    assert [c.bar_left for c in t.columns] == [0, 0, 1]
    assert t.columns[-1].bar_right == 1
    html_ = T.table_html(t, render_cell=lambda c, src: c["children"][0]["text"])
    assert "<thead>" in html_ and ">H1<" in html_ and ">c<" in html_ and 'class="rc-rule-below"' in html_
    assert '<col style="width:18.8%;--tw:18.8">' in html_
