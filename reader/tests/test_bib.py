import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import REAL_TEX, have_latex, run_stage1  # noqa: E402

from psgw_reader import bib  # noqa: E402

SYNTH_BBL = r"""\begin{thebibliography}{10}
\providecommand{\natexlab}[1]{#1}
\providecommand{\url}[1]{\texttt{#1}}
\expandafter\ifx\csname urlstyle\endcsname\relax
  \providecommand{\doi}[1]{doi: #1}\else
  \providecommand{\doi}{doi: \begingroup \urlstyle{rm}\Url}\fi

\bibitem[Alpha et~al.(2020)Alpha, Beta, and Gamma]{Alpha2020}
Ann~B. Alpha, Bo Beta, and Cy O'Gamma.
\newblock A study of {UK} data: \emph{in} {\em situ}.
\newblock \emph{J. Test}, 10\penalty0 (1):\penalty0 1--9, 2020.
\newblock \doi{10.1000/xyz}.

\bibitem[Delta(2019{\natexlab{a}})]{Delta2019a}
Dee Delta.
\newblock Na{\"\i}ve Fran\c{c}ois and Kleppest{\o}.
\newblock Book, 2019{\natexlab{a}}.

\bibitem[Delta(2019{\natexlab{b}})]{Delta2019b}
Dee Delta.
\newblock Second.
\newblock URL \url{http://example.org/a_b}.

\bibitem[Eps(2018)]{Eps2018}
E. Eps.
\newblock Third.

\bibitem[Zeta(2017)]{Zeta2017}
Z. Zeta.
\newblock Fourth.

\bibitem[Eta(2016)]{Eta2016}
Eta.
\newblock Fifth.
\end{thebibliography}
"""


@pytest.fixture(scope="module")
def entries():
    return bib.parse_bbl(SYNTH_BBL)


def test_parse_numbers_and_labels(entries):
    assert [(e.number, e.key) for e in entries] == [(1, "Alpha2020"), (2, "Delta2019a"), (3, "Delta2019b"), (4, "Eps2018"), (5, "Zeta2017"), (6, "Eta2016")]
    a = entries[0]
    assert (a.short, a.year, a.long) == ("Alpha et\u00a0al.", "2020", "Alpha, Beta, and Gamma")
    assert entries[1].year == "2019" and entries[2].year == "2019"


def test_entry_html(entries):
    a = entries[0].html
    assert "Ann\u00a0B. Alpha" in a and "<em>in</em>" in a and "<em>situ</em>" in a
    assert "1\u20139" in a  # en dash
    assert "O\u2019Gamma" in a  # TeX's apostrophe is a right single quote
    assert "2020" in a and "natexlab" not in a
    assert 'href="https://doi.org/10.1000/xyz"' in a
    assert a.count("bib-sep") == 3
    assert "\\" not in entries[0].text and "<" not in entries[0].text
    b = entries[1].text
    assert "Na\u00efve" in b and "Fran\u00e7ois" in b and "Kleppest\u00f8" in b
    assert 'href="http://example.org/a_b"' in entries[2].html


def test_unknown_command_is_an_error():
    bad = SYNTH_BBL.replace("Second.", r"\mysterious{Second}.")
    with pytest.raises(bib.BibError, match="mysterious"):
        bib.parse_bbl(bad)


def test_missing_label_is_an_error():
    with pytest.raises(bib.BibError, match="natbib"):
        bib.parse_bbl("\\begin{thebibliography}{1}\n\\bibitem{k}\nText.\n\\end{thebibliography}")


def test_citep_sorts_and_compresses(entries):
    c = bib.Citations(entries)
    t = lambda *a, **k: bib.citation_text(c.cite(*a, **k))
    assert t("citep", ["Alpha2020"]) == "[1]"
    assert t("citep", ["Eps2018", "Alpha2020"]) == "[1, 4]"
    assert t("citep", ["Delta2019a", "Alpha2020"]) == "[1, 2]"  # two in a row stay separate
    assert t("citep", ["Delta2019b", "Alpha2020", "Delta2019a"]) == "[1\u20133]"  # three compress
    assert t("citep", ["Zeta2017", "Eps2018", "Alpha2020", "Delta2019a"]) == "[1, 2, 4, 5]"
    assert t("citep", ["Zeta2017", "Eta2016", "Eps2018", "Alpha2020"]) == "[1, 4\u20136]"
    assert t("citep", ["Alpha2020"], post="p. 5") == "[1, p. 5]"
    assert t("citep", ["Alpha2020"], pre="see", post="p. 5") == "[see 1, p. 5]"


def test_citet_and_friends(entries):
    c = bib.Citations(entries)
    t = lambda *a, **k: bib.citation_text(c.cite(*a, **k))
    assert t("citet", ["Alpha2020"]) == "Alpha et\u00a0al. [1]"
    assert t("citet", ["Alpha2020", "Eps2018"]) == "Alpha et\u00a0al. [1], Eps [4]"
    assert t("citet", ["Alpha2020"], star=True) == "Alpha, Beta, and Gamma [1]"
    assert t("citealp", ["Alpha2020", "Eps2018"]) == "1, 4"
    assert t("citeauthor", ["Eps2018"]) == "Eps"
    assert t("citeyear", ["Delta2019b"]) == "2019"


def test_unresolved_key_and_command(entries):
    c = bib.Citations(entries)
    with pytest.raises(bib.BibError, match="nope"):
        c.cite("citep", ["nope"])
    with pytest.raises(bib.BibError, match="citenum"):
        c.cite("citenum", ["Alpha2020"])


def test_html_markup_follows_the_page_contract(entries):
    c = bib.Citations(entries)
    h = bib.citation_html(c.cite("citep", ["Delta2019b", "Alpha2020", "Delta2019a"]))
    assert h.startswith("[") and h.endswith("]")
    assert 'href="#cite:Alpha2020"' in h and 'data-ref-type="cite"' in h and 'class="ref"' in h
    assert 'data-keys="Alpha2020 Delta2019a Delta2019b"' in h
    lst = bib.bibliography_html(entries)
    assert lst.startswith('<ol class="bibliography">') and '<li id="cite:Eps2018" data-number="4">' in lst


def test_parse_cite_command():
    s = r"see \citep[e.g.,][p.~3]{A, B} and \citet{C}."
    cmd, star, pre, post, keys, end = bib.parse_cite_command(s, s.index("\\citep"))
    assert (cmd, star, pre, post, keys) == ("citep", False, "e.g.,", "p.~3", ["A", "B"])
    assert s[end:].startswith(" and")
    cmd, star, pre, post, keys, _ = bib.parse_cite_command(s, s.index("\\citet"))
    assert (cmd, pre, post, keys) == ("citet", None, None, ["C"])


def test_aux_check_detects_a_difference(entries):
    aux = "\n".join(
        r"\bibcite{%s}{{%d}{%s}{{%s}}{{}}}" % (e.key, e.number, e.year, e.short.replace("\u00a0", "~"))
        for e in entries
    )
    assert bib.check_against_aux(entries, aux) == []
    assert any("number" in m for m in bib.check_against_aux(entries, aux.replace("{{2}", "{{9}")))


@pytest.mark.skipif(not REAL_TEX.is_file() or not have_latex, reason="the real document or LaTeX is absent")
def test_real_document_citations_match_the_pdf(tmp_path):
    import re
    import unicodedata
    import subprocess

    work = run_stage1(REAL_TEX, tmp_path / "s1")
    stem = REAL_TEX.stem
    entries = bib.read_bbl(work / f"{stem}.bbl")
    aux = (work / f"{stem}.aux").read_text()
    assert bib.check_against_aux(entries, aux) == []
    assert len(entries) == len(bib.aux_numbers(aux)) > 0
    # Every citation in the source resolves, and its numbers are the .aux's.
    text = REAL_TEX.read_text()
    cites = bib.Citations(entries)
    nums = {k: v[0] for k, v in bib.aux_numbers(aux).items()}
    n_cites = 0
    for m in re.finditer(r"\\cite[a-z]*\*?", text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        if "%" in text[line_start : m.start()]:
            continue
        cmd, star, pre, post, keys, _ = bib.parse_cite_command(text, m.start())
        toks = cites.cite(cmd, keys, pre, post, star)
        used = [k for t in toks for k in t.keys]
        assert set(used) == set(keys)
        for t in toks:
            if t.keys and t.text.isdigit():
                assert nums[t.keys[0]] == int(t.text)
        n_cites += 1
    assert n_cites > 0
    # Each entry's text appears in the PDF's reference list (whitespace, hyphens and ligatures ignored).
    pdf = subprocess.run(["pdftotext", str(work / f"{stem}.pdf"), "-"], capture_output=True, text=True).stdout
    squash = lambda s: re.sub(r"[\s\-\u2010\u2011\u00ad]", "", unicodedata.normalize("NFKC", s))
    flat = squash(pdf)
    for e in entries:
        assert squash(e.text.replace("doi:", "doi:")) in flat, e.key


def test_cite_node_in_the_converters_shape(entries):
    c = bib.Citations(entries)
    node = {"type": "cite", "cmd": "citep", "options": "p. 5", "keys": ["Eps2018", "Alpha2020"], "src": [0, 1]}
    assert bib.citation_text(bib.cite_node(c, node)) == "[1, 4, p. 5]"
    with pytest.raises(bib.BibError, match="Nope"):
        bib.cite_node(c, {"cmd": "citet", "keys": ["Nope"]})
