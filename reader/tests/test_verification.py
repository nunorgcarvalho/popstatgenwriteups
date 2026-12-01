"""The verification stage (design 7.1, 8; F6) on synthetic input: the clean source and quote
search, the ends of quoted stretches in the page, F6 with a bundle of this document and of
another version, and the data files. The bundles are tests/verify_bundles.py's."""

import copy
import html
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _helpers  # noqa: E402,F401
import verify_bundles  # noqa: E402

from psgw_reader import build, verification  # noqa: E402

FIXTURE = verify_bundles.TEX
KATEX = build.READER_DIR / "node_modules" / "katex" / "package.json"

needs_tools = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("node") and KATEX.exists()),
    reason="pdflatex, node and the pinned katex (npm ci) are needed")


# -- the clean source and the quote search (no tools needed) ----------------------------------

def test_clean_source_follows_the_translation():
    src = r"A \add{new} word. B \remove{old} word. % comment" + "\n" + r"C \todo{note} end."
    clean = verification.clean_source(src)
    assert len(clean) == len(src)
    assert "add" not in clean and "new" in clean
    assert "old" not in clean and "comment" not in clean and "note" not in clean
    q = verification.QuoteFinder(src)
    (a, b), = q.find("A new word.")
    assert src[a:b].startswith("A \\add{new") and src[a:b].endswith("word.")
    assert q.find("B word. C end.")
    assert not q.find("old word")


def test_quote_near_label_and_ambiguity():
    src = (r"\section{One}\label{sec:a} Same text. \begin{equation}\label{eq:x} x \end{equation}"
           "\n\n" + r"\section{Two}\label{sec:b} Filler words here. Same text.")
    # A locator with one label whose node starts at the display, built by hand.
    eq = type("N", (), {"src": [src.index(r"\begin{equation}"), src.index(r"\end{equation}")]})()
    loc = verification.Locator.__new__(verification.Locator)
    loc.src, loc.labels, loc.boxes = src, {"eq:x": {"node": eq}}, {}
    loc.quotes = verification.QuoteFinder(src)
    loc.places, loc.sections, loc.section_ids, loc.heading_by_title = {}, [], {}, {}
    assert loc.locate({"kind": "quote", "value": "Same text.", "near": None}).reason.startswith(
        "the quoted text occurs 2 times")
    got = loc.locate({"kind": "quote", "value": "Same text.", "near": "eq:x"})
    assert got.place is not None and got.place.quote[0] == src.index("Same text.")
    assert loc.locate({"kind": "quote", "value": "Absent.", "near": None}).place is None


# -- the pipeline with bundles ------------------------------------------------------------------

def _write(tmp: Path, bundle: dict) -> Path:
    p = tmp / "reader.json"
    p.write_text(json.dumps(bundle))
    return p


@pytest.fixture(scope="module")
def full_site(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("vsite")
    out = tmp / "site"
    code, res = build.run(FIXTURE, out, write_site=True, bundle=_write(tmp, verify_bundles.full()))
    return code, res, out


@needs_tools
def test_f6_passes_and_data_files_are_written(full_site):
    code, res, out = full_site
    assert code == 0, res.checks
    assert res.checks["F6"]["status"] == "pass", res.checks["F6"]
    assert res.checks["F6"]["unplaced"] == []
    report = json.loads((out / "build.json").read_text())
    v = report["verification"]
    assert v["items"] == len(verify_bundles.items()) and v["places_with_markers"] >= 15
    idx = (out / "data" / "verification.js").read_text()
    assert idx.startswith('reader.register("verification", ')
    data = json.loads(idx[idx.index(", ") + 2:idx.rindex(")")])
    assert data["schema"] == "psgw.reader_verification/1" and data["document"]["matches"]
    assert data["items"]["claim:eq:v-one"]["place"] == data["items"]["claim:eq:v-one/symbolic"]["place"]
    assert "records" not in data["items"]["claim:eq:v-one"]          # loaded with the card
    item = (out / "data" / "items" / "item-eq-v-one.js").read_text()
    assert item.startswith('reader.register("items/item-eq-v-one", ') and '"records"' in item
    page = (out / "index.html").read_text()
    assert '<script src="data/verification.js"></script>' in page


@needs_tools
def test_quoted_stretches_are_marked_exactly(full_site):
    _, _, out = full_site
    page = (out / "index.html").read_text()
    data = (out / "data" / "verification.js").read_text()
    data = json.loads(data[data.index(", ") + 2:data.rindex(")")])
    want = {
        "claim:Q-unbiased": "It follows that the sample mean is unbiased for every sample size.",
        "claim:Q-variance": "The variance of the sample mean falls as the sample grows.",
        "claim:Q-added": "Here the rows meet the newly added words",
        "assumption:I1": "Every individual is counted once in each generation.",
    }
    for iid, text in want.items():
        pid = data["items"][iid]["place"]
        a = page.index(f'data-place="{pid}" data-edge="start"></span>')
        b = page.index(f'<span class="vq" data-item="{iid}" data-place="{pid}" data-edge="end">')
        between = html.unescape(re.sub(r"<[^>]+>", "", page[page.index(">", a) + 1:b]))
        assert " ".join(between.split()) == text, (iid, between)
    # The glossary's terms inside quoted stretches keep their marks (tests/fixtures/verify has
    # its own glossary.yaml, with "sample mean").
    pid = data["items"]["claim:Q-unbiased"]["place"]
    a = page.index(f'data-place="{pid}" data-edge="start"></span>')
    b = page.index(f'data-place="{pid}" data-edge="end"></span>')
    assert '<span class="term" data-gloss="sample-mean">sample mean</span>' in page[a:b]
    # The second "The sum of the weights is one." is the one near sec:change (the first is near
    # eq:v-row-a): two distinct places.
    assert data["items"]["claim:Q-weights"]["place"] != data["items"]["claim:Q-weights-2"]["place"]


@needs_tools
def test_f6_fails_on_an_item_it_cannot_place(tmp_path):
    b = verify_bundles.full()
    b["items"].append(copy.deepcopy(b["items"][-1]))
    b["items"][-1].update(id="claim:lost", anchor={"kind": "quote", "value": "No such words.",
                                                    "near": None}, order=99)
    code, res = build.run(FIXTURE, tmp_path / "site", write_site=False, bundle=_write(tmp_path, b))
    assert code == 1
    assert res.checks["F6"]["status"] == "fail"
    assert any("claim:lost: not placed" in d for d in res.checks["F6"]["detail"])


@needs_tools
def test_f6_checks_section_and_order(tmp_path):
    b = verify_bundles.full()
    one = next(i for i in b["items"] if i["id"] == "claim:eq:v-one")
    one["section"] = "2 Change"
    one["order"] = 100
    code, res = build.run(FIXTURE, tmp_path / "site", write_site=False, bundle=_write(tmp_path, b))
    assert code == 1
    detail = " ".join(res.checks["F6"]["detail"])
    assert "placed in section '1'" in detail and "claim:eq:v-one (order 100) is placed before" in detail


@needs_tools
def test_another_version_places_by_anchor_and_does_not_fail(tmp_path):
    b = verify_bundles.full()
    b["document"]["digest"] = "0" * 64
    b["items"][-1]["anchor"] = {"kind": "label", "value": "eq:gone", "near": None}
    code, res = build.run(FIXTURE, tmp_path / "site", write_site=True, bundle=_write(tmp_path, b))
    assert code == 0, res.checks
    assert res.checks["F6"]["status"] == "not run"
    assert any("not placed" in w for w in res.warnings)
    data = (tmp_path / "site" / "data" / "verification.js").read_text()
    assert '"matches":false' in data and '"unplaced":["assumption:I1"]' in data


def test_a_quote_end_never_cuts_a_glossary_term():
    """A split inside a marked term moves outside it, and each piece keeps its own terms."""
    from psgw_reader.emit import esc
    from psgw_reader.glossary import text_html
    from psgw_reader.tex.ir import Node
    n = Node("text", text="the sample mean is unbiased and the sample mean falls")
    n["terms"] = [[4, 15, "sample-mean"], [36, 47, "sample-mean"]]
    s, e = '<i data-edge="start"></i>', '<i data-edge="end"></i>'
    m = {"before": [], "after": [], "at": [(8, s), (41, e)]}   # both inside a term
    out = verification.render_marked(None, n, m, lambda x: text_html(x, esc))
    term = '<span class="term" data-gloss="sample-mean">sample mean</span>'
    assert out == f"the {s}{term} is unbiased and the {term}{e} falls"


def test_bundle_schema_is_checked(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"schema": "something/1"}))
    with pytest.raises(verification.BundleError):
        verification.load_bundle(p)
