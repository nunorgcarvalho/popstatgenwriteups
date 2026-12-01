"""The build pipeline (design section 3): LaTeX, conversion, fidelity checks F1 to F5, math,
and emission of the site. ``check`` runs everything except writing the site.
"""

from __future__ import annotations

import collections
import datetime
import hashlib
import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import latex, mathrender
from .tex.ir import Node
from .tex.parser import ConverterBug, Parser, State, TexError, coverage, finalize_sources
from .tex.resolve import Resolver, resolve_tree

READER_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = READER_DIR.parent
DEFAULT_DOC = REPO_DIR / "writeups" / "statistical_genetics" / "relative_covariance" / \
    "relative_covariance.tex"
TEMPLATES = Path(__file__).resolve().parent / "templates"
STATIC = READER_DIR / "static"
KATEX_DIST = READER_DIR / "node_modules" / "katex" / "dist"

# The order in which the interface's classic scripts are included (task T3 owns the list; the
# scripts share one namespace object, so order matters). Scripts present in static/ but not
# listed here are added after these, alphabetically.
# strings.js and state.js go in <head>, so the remembered theme applies before the first paint;
# the others go at the end of <body>. reader.js starts the interface on DOMContentLoaded, so a
# script missing from the list still loads in time.
HEAD_SCRIPTS = ["strings.js", "state.js"]
SCRIPT_ORDER = ["popover.js", "cards.js", "outline.js", "glossary.js", "verify.js", "reader.js"]

CHECK_NAMES = {
    "F1": "coverage: every source character in one node, or a comment, \\toagent or preamble",
    "F2": "strictness: no unknown command or environment",
    "F3": "numbering: every label's number equals the .aux",
    "F4": "references: every \\ref, \\eqref, \\cite, \\assumptionid resolves",
    "F5": "math: every formula typesets in KaTeX with errors thrown",
    "F6": "verification: every item of the bundle is placed, in the section and order the plan "
          "recorded (with a bundle of this document)",
    "F7": "glossary: wrapping symbols leaves the width of every formula unchanged (headless "
          "browser, within half a pixel)",
}
# The checks a build must pass to write a site (design 4.9); `check` also fails on the others.
BUILD_CHECKS = ("F1", "F2", "F3", "F4", "F5")


def default_out(doc: Path) -> Path:
    user = latex.env_user()
    scratch = Path("/n/scratch/users") / user[0] / user
    base = scratch if scratch.is_dir() else READER_DIR / "_build"
    return base / "psgw_reader" / doc.stem


@dataclass
class Result:
    checks: dict[str, dict[str, Any]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)

    def set(self, cid: str, ok: bool | None, detail: Any = None, **extra: Any) -> None:
        self.checks[cid] = {"check": CHECK_NAMES.get(cid, cid),
                            "status": "pass" if ok else ("not run" if ok is None else "fail"),
                            "detail": detail, **extra}

    @property
    def ok(self) -> bool:
        """No check failed (a check that could not run, F7 without a browser, is a warning)."""
        return all(c["status"] != "fail" for k, c in self.checks.items() if k in CHECK_NAMES)

    @property
    def ok_for_build(self) -> bool:
        return all(self.checks.get(k, {}).get("status") == "pass" for k in BUILD_CHECKS)


@dataclass
class Conversion:
    src: str
    parser: Parser
    root: Node


def convert(doc: Path) -> Conversion:
    """Stage 2 alone: the tree with source ranges (raises TexError on an unknown construct)."""
    src = doc.read_text()
    ps = Parser(src, State(path=doc.name))
    root = ps.parse_document()
    finalize_sources(ps, root)
    return Conversion(src, ps, root)


def compare_numbers(labels: dict[str, dict[str, Any]], aux_labels: dict[str, str]) -> list[str]:
    """F3: every label of the tree against the .aux, and every document label of the .aux
    against the tree (hyperref's own bookkeeping labels are not the document's)."""
    out = []
    for name, lab in labels.items():
        want = aux_labels.get(name)
        if want is None:
            out.append(f"{name}: not in the .aux")
        elif (lab["number"] or "") != want:
            out.append(f"{name}: converter {lab['number']!r}, LaTeX {want!r}")
    for name in aux_labels:
        if name not in labels and not name.endswith("@cref") and name not in ("LastPage",):
            out.append(f"{name}: in the .aux but not found by the converter")
    return out


def code_digest() -> str:
    h = hashlib.sha256()
    for p in sorted((READER_DIR / "psgw_reader").rglob("*.py")) + [READER_DIR / "js" /
                                                                    "render_math.mjs"]:
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def default_bundle(doc: Path) -> Path | None:
    """The bundle beside the document (design 3.1), if there is one."""
    p = doc.parent / "verification" / "report" / "reader.json"
    return p if p.exists() else None


def run(doc: Path, out: Path, write_site: bool, fresh: bool = False,
        node_bin: str = "node", glossary_path: Path | None = None,
        bundle: Path | None = None) -> tuple[int, Result]:
    """Run the pipeline. Exit code 0 when the checks pass (and, for a build, the site is
    written), 1 when a check fails, 2 when a tool is missing or fails. A build writes the site
    when F1 to F5 pass and F6 does not fail; ``check`` also fails on F7. The glossary is
    ``glossary_path``, else the glossary.yaml beside the document, if there is one; the
    verification bundle is ``bundle``, else verification/report/reader.json beside it."""
    res = Result()
    doc = doc.resolve()
    src = doc.read_text()
    inputs = latex.find_inputs(doc, src)
    cache = out / ".cache"
    cache.mkdir(parents=True, exist_ok=True)

    # Stage 1: LaTeX.
    try:
        run1 = latex.run_latex(inputs, cache, fresh=fresh)
    except (latex.LatexError, FileNotFoundError) as e:
        res.warnings.append(f"stage 1 (LaTeX) failed: {e}")
        return 2, res
    aux = latex.read_aux(run1.aux)
    res.report["latex"] = {"dir": str(run1.dir), "cached": run1.cached,
                           "labels": len(aux["labels"]), "citations": len(aux["cites"])}

    # Stage 2: conversion (F2 on the way).
    try:
        conv = convert(doc)
    except TexError as e:
        res.set("F2" if e.check == "F2" else e.check, False, str(e))
        for cid in CHECK_NAMES:
            res.checks.setdefault(cid, {"check": CHECK_NAMES[cid], "status": "not run",
                                        "detail": "conversion stopped"})
        return 1, res
    except ConverterBug as e:
        res.warnings.append(f"converter bug: {e}")
        return 2, res
    res.set("F2", True, "no unknown construct")
    st = conv.parser.st

    # F1.
    cov = coverage(conv.parser, conv.root)
    summary = {k: {"ranges": v["count"], "chars": v["chars"]}
               for k, v in sorted(cov["not_rendered"].items())}
    res.set("F1", cov["ok"],
            {"unclaimed": cov["unclaimed"], "orphaned": cov["orphaned"]} if not cov["ok"]
            else f"{cov['chars_total']} characters; not rendered, by category: "
                 + ", ".join(f"{k} {v['ranges']} ranges / {v['chars']} chars"
                             for k, v in summary.items()),
            not_rendered=summary)
    res.report["not_rendered"] = cov["not_rendered"]

    # F3.
    diffs = compare_numbers(st.labels, aux["labels"])
    res.set("F3", not diffs, diffs or f"{len(st.labels)} labels agree with the .aux"
            + (" (fresh LaTeX run)" if not run1.cached else " (cached LaTeX run)"))

    # F4.
    resolver = Resolver(st.labels, st.boxes, aux["cites"])
    resolve_tree(conv.root, conv.src, resolver)
    n_refs = sum(1 for n in conv.root.walk() if n.type in ("ref", "cite")) + \
        sum(len(n.get("refs", [])) for n in conv.root.walk() if n.type in ("math", "display"))
    res.set("F4", not resolver.failures, resolver.failures or f"{n_refs} references resolve")

    # F5 (stage 6), with the glossary's symbols wrapped (design 6.2).
    sty = sorted(inputs.tex_dir.glob("*.sty")) if inputs.tex_dir else []
    macros = mathrender.collect_macros(sty, src)
    gl, matcher = load_glossary(doc, glossary_path, macros, res)
    if matcher is not None:
        mathrender.SYMBOL_WRAPPER = lambda tex, node: matcher.wrap(
            tex, where=f"line {node.get('_line') or node.get('line')}", fid=node.nid)
    try:
        math = mathrender.typeset(st.displays, st.inline_math, macros, node_bin=node_bin,
                                  workdir=cache)
    except (mathrender.MathToolError, FileNotFoundError) as e:
        res.set("F5", None, f"KaTeX could not run: {e}")
        res.warnings.append(str(e))
        return 2, res
    finally:
        mathrender.SYMBOL_WRAPPER = None
    res.set("F5", not math.errors, math.errors or
            f"{math.count} formulas typeset ({len(st.displays)} displays, "
            f"{len(st.inline_math)} inline) by KaTeX {math.katex_version}")
    res.report["katex"] = math.katex_version

    # F7: the wrappers leave every formula's width unchanged.
    if matcher is not None:
        check_f7(st, macros, matcher, math, cache, node_bin, res)

    # Counts and the two align blocks with a number per row (design 4.5).
    res.report["counts"] = dict(collections.Counter(n.type for n in conv.root.walk()))
    res.report["multiline_displays"] = [
        {"line": d.get("_line"), "env": d["env"],
         "rows": [{"number": r["number"], "labels": r["labels"]} for r in d["rows"]
                  if r["number"]]}
        for d in st.displays if d.get("multiline")]

    # Stage 5: verification (design 7.1; F6).
    vstage = None
    bundle = bundle if bundle is not None else default_bundle(doc)
    if bundle is not None:
        from . import verification
        try:
            vstage = verification.run_f6(res, Path(bundle), src, conv, st, math.html, aux["cites"])
        except verification.BundleError as e:
            res.warnings.append(f"verification: {e}")
            return 2, res

    if not write_site:
        return (0 if res.ok else 1), res
    if not res.ok_for_build or res.checks.get("F6", {}).get("status") == "fail":
        # F6 fails only with a bundle of this very document whose items the reader cannot
        # place where the plan did: the two readers of the .tex disagree (design 4.9).
        res.warnings.append("site not written: a fidelity check failed")
        return 1, res
    if not res.ok:
        res.warnings.append("a check after F5 failed (see checks); the site is written anyway")

    # Stage 3 (figures) and the reference list: the figure and citation stage (task T2).
    figs, entries = stage_figures_and_bib(doc, src, conv, run1, out, cache, res)

    # Stage 7: emit, with the glossary's terms, appendix and data file (design 6.3, 6.4), and
    # the ends of the quoted stretches verification items sit at (design 7.1).
    from . import emit
    gpage = None
    if gl is not None:
        gpage = glossary_page(gl, matcher, conv, st, macros, cache, node_bin, res)
        emit.GLOSSARY_RENDERER = lambda n, em: gpage.appendix_html()
    try:
        em = emit.Emitter(math.html, aux["cites"], figs, entries)
        if vstage is not None:
            em.marks = vstage.marks
        article = em.blocks(conv.root.children)
    finally:
        emit.GLOSSARY_RENDERER = None
    res.warnings.extend(em.warnings)
    data_scripts = []
    gfile = out / "data" / "glossary.js"
    if gpage is not None:
        gfile.parent.mkdir(parents=True, exist_ok=True)
        gfile.write_text(gpage.data_js(set(res.report["glossary"]["terms"]["homes_found"]),
                                       em.ids))
        data_scripts.append("glossary.js")
    elif gfile.exists():
        gfile.unlink()
    if vstage is not None:
        from . import verification
        res.report["verification"] = verification.write_data(out, vstage)
        data_scripts.append("verification.js")
    else:
        for stale in [out / "data" / "verification.js", *(out / "data" / "items").glob("*.js")]:
            stale.unlink(missing_ok=True)
    write_site_files(out, conv, article, st.title or doc.stem, data_scripts)
    res.report["inputs"] = {str(p.relative_to(REPO_DIR)) if p.is_relative_to(REPO_DIR) else str(p):
                            latex.file_digest(p) for p in inputs.all_files}
    if gl is None:
        res.report["glossary"] = "not loaded: no glossary.yaml beside the document"
    if vstage is None:
        res.report["verification"] = "not loaded: no bundle (--bundle, or " \
                                     "verification/report/reader.json beside the document)"
    write_build_json(out, doc, res)
    return 0, res


def stage_figures_and_bib(doc: Path, src: str, conv: Conversion, run1: latex.LatexRun,
                          out: Path, cache: Path, res: Result):
    """Every TikZ picture compiled to SVG (cached by content) and the .bbl's reference list.
    A picture that fails is a warning and stays a placeholder in the page."""
    from . import bib, figures
    figs: dict[tuple[int, int], Any] = {}
    try:
        specs = figures.specs_from_tree(conv.root.to_json(), doc.parent)
        stage = figures.FigureStage(figures.Preamble.from_document(doc, src), cache)
        results = stage.render_all(specs, out)
        for r in results:
            if r.spec.src is not None:
                figs[tuple(r.spec.src)] = r
        res.report["figures"] = figures.stage_report(results)
    except figures.FigureError as e:
        res.warnings.append(f"figure stage: {e}")
    entries = None
    if run1.bbl is not None:
        try:
            entries = bib.read_bbl(run1.bbl)
            problems = bib.check_against_aux(entries, run1.aux.read_text())
            res.warnings.extend(f"bibliography: {p}" for p in problems)
            res.report["bibliography"] = {"entries": len(entries)}
        except bib.BibError as e:
            res.warnings.append(f"bibliography: {e}")
    return figs, entries


def load_glossary(doc: Path, path: Path | None, macros: dict[str, str], res: Result):
    """The glossary and its symbol matcher, or (None, None) when there is none or it cannot be
    read (a warning then)."""
    from . import glossary
    path = path or glossary.find_glossary(doc)
    if path is None:
        return None, None
    try:
        gl = glossary.load(path)
        matcher = glossary.SymbolMatcher(gl, macros)
    except (glossary.GlossaryError, OSError, ValueError) as e:
        res.warnings.append(f"glossary not loaded: {e}")
        return None, None
    res.warnings.extend(f"glossary: {e}" for e in gl.errors)
    res.report["glossary"] = {"file": str(path), "entries": len(gl.entries)}
    return gl, matcher


def check_f7(st: Any, macros: dict[str, str], matcher: Any, math: Any, cache: Path,
             node_bin: str, res: Result) -> None:
    """F7: each formula with a wrapped symbol, typeset again without the wrappers, must have
    the same width (design 4.9)."""
    from . import glossary
    res.report["glossary"]["symbols"] = matcher.report()
    ids = matcher.formulas_wrapped
    displays = [n for n in st.displays if n.nid in ids]
    inline = [n for n in st.inline_math if n.nid in ids]
    try:
        plain = mathrender.typeset(displays, inline, macros, node_bin=node_bin, workdir=cache)
        pairs = [(str(n.nid), f"line {n.get('_line') or n.get('line')}", plain.html[n.nid],
                  math.html[n.nid]) for n in displays + inline
                 if n.nid in plain.html and n.nid in math.html]
        f7 = glossary.check_f7(pairs, cache / "f7", KATEX_DIST / "katex.min.css",
                               node_bin=node_bin)
    except (glossary.F7Unavailable, mathrender.MathToolError, OSError) as e:
        res.set("F7", None, f"not run: {e}")
        res.warnings.append(f"F7 not run: {e}")
        return
    res.set("F7", not f7["over"],
            f"{f7['formulas']} formulas with glossary symbols; largest width change "
            f"{f7['max_width_diff_px']} px" if not f7["over"] else f7["over"][:20], **{
                k: f7[k] for k in ("formulas", "max_width_diff_px", "max_height_diff_px",
                                   "tolerance_px")})


def glossary_page(gl: Any, matcher: Any, conv: Conversion, st: Any, macros: dict[str, str],
                  cache: Path, node_bin: str, res: Result):
    """Terms marked in the tree, and the glossary's own math typeset, for the emitter."""
    from . import glossary
    terms = glossary.TermMatcher(gl).run(conv.root)
    boxes = {f"{n['kind']}.{n['id']}" for n in conv.root.walk() if n.type == "box"}
    page = glossary.GlossaryPage(gl, matcher, st.labels, boxes)
    page.collect()
    rendered: dict[str, str] = {}
    try:
        data = mathrender.render_items(list(page.math_items.values()), macros,
                                       node_bin=node_bin, workdir=cache)
        for r in data["results"]:
            rendered[r["id"]] = r["html"] if "html" in r else "!" + r["error"]
    except (mathrender.MathToolError, OSError) as e:
        res.warnings.append(f"glossary math not typeset: {e}")
    page.fill(rendered)
    res.warnings.extend(f"glossary math: {e['error'][:200]} in {e['tex']!r}" for e in page.errors)
    rep = terms.to_json()
    rep["homes_found"] = sorted(terms.homes)
    res.report["glossary"]["terms"] = rep
    return page


def write_site_files(out: Path, conv: Conversion, article: str, title: str,
                     data_scripts: list[str] = ()) -> None:
    import jinja2

    assets = out / "assets"
    if assets.exists():
        shutil.rmtree(assets)
    # figures/ is written by the figure stage before this.
    assets.mkdir(parents=True)
    shutil.copy(KATEX_DIST / "katex.min.css", assets / "katex.min.css")
    shutil.copytree(KATEX_DIST / "fonts", assets / "fonts")
    scripts: list[str] = []
    head_scripts: list[str] = []
    if (STATIC / "reader.css").exists():
        for p in STATIC.iterdir():
            if p.is_file():
                shutil.copy(p, assets / p.name)
        present = {p.name for p in STATIC.glob("*.js")}
        head_scripts = [s for s in HEAD_SCRIPTS if s in present]
        scripts = [s for s in SCRIPT_ORDER if s in present] + \
            sorted(present - set(SCRIPT_ORDER) - set(HEAD_SCRIPTS))
    else:
        from .tables import TABLE_CSS
        css = (TEMPLATES / "minimal.css").read_text() + "\n" + TABLE_CSS
        (assets / "reader.css").write_text(css)
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TEMPLATES)),
                             autoescape=False, keep_trailing_newline=True)
    page = env.get_template("page.html.j2").render(title=title, article=article,
                                                   scripts=scripts, head_scripts=head_scripts,
                                                   data_scripts=list(data_scripts))
    (out / "index.html").write_text(page)
    (out / "document.json").write_text(json.dumps(conv.root.to_json()))


def write_build_json(out: Path, doc: Path, res: Result) -> None:
    data = {
        "built": datetime.datetime.now().isoformat(timespec="seconds"),
        "document": str(doc),
        "reader_code": code_digest(),
        "checks": res.checks,
        "warnings": res.warnings,
        **res.report,
    }
    (out / "build.json").write_text(json.dumps(data, indent=1))


# -- doctor -----------------------------------------------------------------------------------

def doctor() -> tuple[int, list[tuple[str, str, str]]]:
    rows: list[tuple[str, str, str]] = []

    def which(name: str) -> str:
        return shutil.which(name) or ""

    def version(cmd: list[str]) -> str:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return (r.stdout or r.stderr).strip().splitlines()[0]
        except (OSError, subprocess.SubprocessError, IndexError):
            return ""

    for tool in ("pdflatex", "bibtex", "pdftocairo", "gs", "node", "npm"):
        p = which(tool)
        rows.append((tool, "present" if p else "absent", p))
    try:
        r = subprocess.run(["kpsewhich", "standalone.cls"], capture_output=True, text=True,
                           timeout=30)
        sc = r.stdout.strip()
    except OSError:
        sc = ""
    rows.append(("standalone.cls", "present" if sc else "absent", sc))
    kpkg = READER_DIR / "node_modules" / "katex" / "package.json"
    want = json.loads((READER_DIR / "package.json").read_text())["dependencies"]["katex"]
    have = json.loads(kpkg.read_text())["version"] if kpkg.exists() else ""
    rows.append(("katex (npm)", "present" if have == want else
                 ("absent" if not have else f"version {have}, pinned {want}"),
                 f"{have} (run `npm ci` in reader/ if absent)" if have else "run `npm ci` in reader/"))
    if which("node") and have:
        r = subprocess.run(["node", "-e", "import('katex').then(k=>console.log(k.default.version))"],
                           capture_output=True, text=True, cwd=READER_DIR)
        ok = r.returncode == 0 and r.stdout.strip() == have
        rows.append(("node runs katex", "yes" if ok else "no", r.stdout.strip() or r.stderr[-200:]))
    pw = Path.home() / ".cache" / "ms-playwright"
    chromium = sorted(pw.glob("chromium-*")) if pw.is_dir() else []
    rows.append(("chromium (playwright)", "present" if chromium else "absent",
                 str(chromium[-1]) if chromium else ""))
    for mod in ("yaml", "jinja2"):
        try:
            __import__(mod)
            rows.append((f"python: {mod}", "present", ""))
        except ImportError:
            rows.append((f"python: {mod}", "absent", ""))
    have_map = {r[0]: r[1] in ("present", "yes") for r in rows}
    stages = [
        ("1 latex", have_map["pdflatex"] and have_map["bibtex"]),
        ("2 convert", True),
        ("3 figures", have_map["pdflatex"] and have_map["pdftocairo"]
         and have_map["standalone.cls"]),
        ("6 math (build time)", have_map.get("node runs katex", False)),
        ("7 emit", have_map["python: jinja2"]),
        ("shots (playwright)", have_map["chromium (playwright)"] and have_map["node"]),
    ]
    for name, ok in stages:
        rows.append((f"stage {name}", "can run" if ok else "cannot run", ""))
    essential = have_map["pdflatex"] and have_map["bibtex"] and have_map.get("node runs katex",
                                                                             False)
    return (0 if essential else 1), rows
