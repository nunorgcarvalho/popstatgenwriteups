"""Stage 3 of the reader build: TikZ pictures to SVG (reader_design.md, section 4.6).

Each ``tikzpicture`` of a document, whether written inline or pulled in with
``\\input{figures/....tikz}``, is compiled ALONE as a ``standalone`` document that loads the
writeup's own packages (``config.sty`` and ``macros.sty`` among them), then ``pdftocairo -svg``
turns the resulting PDF page into an SVG. The labels inside a figure are therefore typeset by
LaTeX exactly as in the PDF; glyphs come out as vector paths, so the SVG needs no fonts.

The stage is cached by content: the key is a digest of the standalone source, of every package
file the preamble loads, and of the two tools' versions. A second build with unchanged inputs
compiles nothing.

Two ways in, both producing :class:`FigureSpec` objects:

* :func:`find_figures` scans the ``.tex`` text itself. It is what lets this stage run, and be
  tested, without the document converter.
* :func:`specs_from_tree` reads the converter's ``document.json`` tree (design section 4.3: a
  ``float`` node of kind figure whose body holds ``figure_body`` nodes). It is written against the
  design's node types; the field names it expects are listed in its docstring.

Command line (stand-alone use)::

    python -m psgw_reader.figures WRITEUP.tex --out OUTDIR [--cache DIR]

On compute nodes ``latexmk`` needs the module perl first on PATH; this stage calls ``pdflatex``
directly and never touches perl.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable, Sequence

from ._texscan import blank_comments, iter_envs, match_brace, read_group, read_optional

STAGE_VERSION = "figures/1"

# Environments that hold a figure. sidewaysfigure is shown upright (design 4.6).
FIGURE_ENVS = ("figure", "figure*", "sidewaysfigure")

# Packages a standalone picture must not load: the class itself and anything that only makes
# sense on a full page.
_SKIP_PACKAGES = {"standalone", "geometry"}


class FigureError(RuntimeError):
    """A picture failed to compile or convert; the message carries the LaTeX log tail."""


# --------------------------------------------------------------------------------------
# The writeup's preamble, as far as a lone picture needs it
# --------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Preamble:
    """What a standalone picture borrows from its writeup's preamble."""

    font_size: str  # '10pt', '11pt' or '12pt'
    packages: tuple[tuple[str, str], ...]  # (options, name) from the document's \usepackage lines
    input_dirs: tuple[Path, ...]  # where LaTeX finds config.sty, macros.sty, figures/...

    @classmethod
    def from_document(cls, tex_path: Path | str, text: str | None = None) -> "Preamble":
        """Read ``\\documentclass``, ``\\usepackage`` and ``\\input@path`` from the document."""
        tex_path = Path(tex_path).resolve()
        src = text if text is not None else tex_path.read_text(encoding="utf-8")
        head = blank_comments(src.split("\\begin{document}", 1)[0])
        size = "12pt"
        m = re.search(r"\\documentclass\s*(\[([^\]]*)\])?", head)
        if m and m.group(2):
            for opt in (o.strip() for o in m.group(2).split(",")):
                if opt in ("10pt", "11pt", "12pt"):
                    size = opt
        packages: list[tuple[str, str]] = []
        for m in re.finditer(r"\\(?:usepackage|RequirePackage)\s*(?:\[([^\]]*)\])?\s*\{([^}]*)\}", head):
            opts = (m.group(1) or "").strip()
            for name in (n.strip() for n in m.group(2).split(",")):
                if name and name not in _SKIP_PACKAGES:
                    packages.append((opts, name))
        dirs: list[Path] = []
        m = re.search(r"\\def\\input@path\s*\{((?:\{[^{}]*\})+)\}", head)
        if m:
            for d in re.findall(r"\{([^{}]*)\}", m.group(1)):
                dirs.append((tex_path.parent / d).resolve())
        dirs.append(tex_path.parent)
        return cls(size, tuple(packages), tuple(dirs))

    def source_for(self, tikz: str) -> str:
        """The complete standalone document for one picture."""
        lines = [f"\\documentclass[{self.font_size},border=2pt]{{standalone}}"]
        for opts, name in self.packages:
            lines.append(f"\\usepackage{'[' + opts + ']' if opts else ''}{{{name}}}")
        lines += ["\\begin{document}", tikz.strip("\n"), "\\end{document}", ""]
        return "\n".join(lines)

    def package_files(self) -> list[Path]:
        """The .sty files the preamble resolves in ``input_dirs`` (digested into the cache key)."""
        found: list[Path] = []
        for _, name in self.packages:
            for d in self.input_dirs:
                p = d / f"{name}.sty"
                if p.is_file():
                    found.append(p)
                    break
        return found


# --------------------------------------------------------------------------------------
# What to compile
# --------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class FigureSpec:
    """One ``tikzpicture`` to turn into an SVG."""

    key: str  # the float's label (fig:am-pair), or fig:unlabeled-<n>
    index: int  # position of this picture within its float, from 0
    count: int  # number of pictures in the float
    tikz: str  # complete tikzpicture source, with any \definecolor lines that precede it in its file
    origin: str  # 'inline' or the \input path as written
    src: tuple[int, int] | None = None  # character range in the .tex (the picture or its \input)
    fit_width: bool = False  # wrapped in \resizebox{\linewidth}{!}{...} in the PDF
    sideways: bool = False  # inside sidewaysfigure in the PDF

    @property
    def name(self) -> str:
        """File stem under ``figures/``: the label with ':' made '.' (a ':' would read as a URL scheme)."""
        stem = re.sub(r"[^A-Za-z0-9._-]", "_", self.key.replace(":", "."))
        return stem if self.count == 1 else f"{stem}-{self.index + 1}"


_PICTURE = re.compile(r"\\begin\{tikzpicture\}")
_INPUT = re.compile(r"\\input\s*\{([^}]*)\}")


def _read_tikz_file(base_dir: Path, rel: str) -> str:
    p = (base_dir / rel).resolve()
    if not p.suffix:
        p = p.with_suffix(".tex")
    try:
        return p.read_text(encoding="utf-8")
    except OSError as e:
        raise FigureError(f"cannot read \\input{{{rel}}}: {e}") from e


def _pictures_in(text: str, base: int, base_dir: Path) -> list[tuple[str, str, int, int, bool]]:
    """Pictures in ``text`` (a figure body, comments blanked): (tikz, origin, start, end, fit_width)."""
    found: list[tuple[str, str, int, int, bool]] = []
    pos = 0
    while pos < len(text):
        m_pic, m_in = _PICTURE.search(text, pos), _INPUT.search(text, pos)
        cands = [m for m in (m_pic, m_in) if m]
        if not cands:
            break
        m = min(cands, key=lambda x: x.start())
        before = text[max(0, m.start() - 60) : m.start()]
        fit = bool(re.search(r"\\resizebox\s*\{\\(?:line|text)width\}\s*\{!\}\s*\{\s*$", before))
        if m is m_pic:
            env = next(iter_envs(text, "tikzpicture", start=m.start()))
            found.append((text[env.start : env.end], "inline", base + env.start, base + env.end, fit))
            pos = env.end
        else:
            rel = m.group(1).strip()
            body = _read_tikz_file(base_dir, rel)
            if _PICTURE.search(blank_comments(body)):
                found.append((body, rel, base + m.start(), base + m.end(), fit))
            pos = m.end()
    return found


def find_figures(tex_text: str, base_dir: Path | str) -> list[FigureSpec]:
    """Every tikzpicture of a document, in document order, found by scanning the source.

    ``base_dir`` is the directory ``\\input`` paths are relative to (the writeup's directory).
    A picture outside any figure environment gets the key ``fig:unlabeled-<n>``.
    """
    base_dir = Path(base_dir)
    text = blank_comments(tex_text)
    specs: list[FigureSpec] = []
    unlabeled = 0
    covered: list[tuple[int, int]] = []

    def add_float(body: str, base: int, label: str | None, sideways: bool) -> None:
        nonlocal unlabeled
        pics = _pictures_in(body, base, base_dir)
        if not pics:
            return
        key = label
        if key is None:
            unlabeled += 1
            key = f"fig:unlabeled-{unlabeled}"
        for i, (tikz, origin, a, b, fit) in enumerate(pics):
            specs.append(FigureSpec(key, i, len(pics), tikz, origin, (a, b), fit, sideways))

    for env in iter_envs(text, *FIGURE_ENVS):
        body = text[env.body_start : env.body_end]
        covered.append((env.start, env.end))
        m = re.search(r"\\label\s*\{([^}]*)\}", body)
        add_float(body, env.body_start, m.group(1).strip() if m else None, env.name == "sidewaysfigure")

    # Pictures not inside a figure environment.
    rest = list(text)
    for a, b in covered:
        rest[a:b] = " " * (b - a)
    outside = "".join(rest).split("\\begin{document}", 1)
    body = outside[-1]
    base = len(text) - len(body)
    for tikz, origin, a, b, fit in _pictures_in(body, base, base_dir):
        unlabeled += 1
        specs.append(FigureSpec(f"fig:unlabeled-{unlabeled}", 0, 1, tikz, origin, (a, b), fit, False))
    specs.sort(key=lambda s: (s.src or (0, 0))[0])
    return specs


def specs_from_tree(tree: dict, base_dir: Path | str) -> list[FigureSpec]:
    """Figure specs from the converter's tree (``document.json``, design section 4.3).

    Expected shape, as the converter's ``Node.to_json()`` writes it: a ``float`` node with
    ``kind == "figure"``, ``label`` (or None) and ``sideways`` (bool); anywhere below it (a
    ``floatcard`` wrapper is transparent) ``figure_body`` nodes, each with ``source`` (``"inline"``
    or ``"file"``), ``tikz`` (the picture's source, inline) or ``path`` (the ``\\input`` path, read
    relative to ``base_dir``), and ``resize`` (True when wrapped in ``\\resizebox``). Every node
    has ``src: [start, end]``. Floats are found at any depth, in document order.
    """
    base_dir = Path(base_dir)
    out: list[FigureSpec] = []
    unlabeled = 0

    def bodies_of(node) -> list[dict]:
        found: list[dict] = []
        stack = list(reversed(node.get("children", [])))
        while stack:
            n = stack.pop()
            if not isinstance(n, dict):
                continue
            if n.get("type") == "figure_body":
                found.append(n)
            elif n.get("type") != "float":
                stack.extend(reversed(n.get("children", [])))
        return found

    def walk(node):
        nonlocal unlabeled
        if isinstance(node, dict):
            if node.get("type") == "float" and node.get("kind") == "figure":
                bodies = bodies_of(node)
                key = node.get("label")
                if key is None and bodies:
                    unlabeled += 1
                    key = f"fig:unlabeled-{unlabeled}"
                for i, b in enumerate(bodies):
                    if b.get("source") == "file" or ("tikz" not in b and "path" in b):
                        origin = b["path"]
                        tikz = _read_tikz_file(base_dir, origin)
                    else:
                        origin, tikz = "inline", b["tikz"]
                    src = tuple(b["src"]) if b.get("src") else None
                    out.append(FigureSpec(key, i, len(bodies), tikz, origin, src, bool(b.get("resize")), bool(node.get("sideways"))))
                return
            for v in node.get("children", []):
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(tree)
    return out


# --------------------------------------------------------------------------------------
# Compiling
# --------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class FigureResult:
    spec: FigureSpec
    svg: Path  # the file under the output directory's figures/ (or the cache entry if no out_dir)
    width_pt: float
    height_pt: float
    digest: str
    cached: bool

    @property
    def href(self) -> str:
        return f"figures/{self.spec.name}.svg"


def _tool_version(cmd: Sequence[str]) -> str:
    try:
        r = subprocess.run(list(cmd), capture_output=True, text=True, timeout=30)
        return ((r.stdout or "") + (r.stderr or "")).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return "missing"


def tool_status() -> dict[str, str]:
    """For ``doctor``: where each tool this stage needs is, or ``''`` if it is absent."""
    out = {}
    for tool in ("pdflatex", "pdftocairo"):
        out[tool] = shutil.which(tool) or ""
    try:
        r = subprocess.run(["kpsewhich", "standalone.cls"], capture_output=True, text=True, timeout=30)
        out["standalone.cls"] = r.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out["standalone.cls"] = ""
    return out


_SVG_SIZE = re.compile(r'<svg\b[^>]*?\bwidth="([\d.]+)(?:pt|px)?"[^>]*?\bheight="([\d.]+)(?:pt|px)?"')
_ID = re.compile(r'\bid="([^"]+)"')
_HREF = re.compile(r'(xlink:href="#|href="#|url\(#)([^")]+)')


def prefix_svg_ids(svg: str, prefix: str) -> str:
    """Give every ``id`` in an SVG a unique prefix, so several can be inlined in one page."""
    svg = _ID.sub(lambda m: f'id="{prefix}-{m.group(1)}"', svg)
    return _HREF.sub(lambda m: f"{m.group(1)}{prefix}-{m.group(2)}", svg)


def svg_size(svg: str) -> tuple[float, float]:
    m = _SVG_SIZE.search(svg)
    if not m:
        raise FigureError("SVG has no width and height on its root element")
    return float(m.group(1)), float(m.group(2))


class FigureStage:
    """Compiles :class:`FigureSpec` objects to SVG, cached by content under ``cache_dir``."""

    def __init__(self, preamble: Preamble, cache_dir: Path | str, timeout: int = 120):
        self.preamble = preamble
        self.cache_dir = Path(cache_dir) / "figures"
        self.timeout = timeout
        self._versions: str | None = None

    # -- keys ------------------------------------------------------------------------

    def _tools(self) -> str:
        if self._versions is None:
            self._versions = _tool_version(["pdflatex", "--version"]) + "|" + _tool_version(["pdftocairo", "-v"])
        return self._versions

    def digest(self, spec: FigureSpec) -> str:
        h = hashlib.sha256()
        h.update(STAGE_VERSION.encode())
        h.update(self._tools().encode())
        h.update(self.preamble.source_for(spec.tikz).encode())
        for p in self.preamble.package_files():
            h.update(p.name.encode())
            h.update(p.read_bytes())
        return h.hexdigest()

    # -- compiling -------------------------------------------------------------------

    def render(self, spec: FigureSpec) -> FigureResult:
        """Compile one picture (or take it from the cache) and return its result."""
        digest = self.digest(spec)
        entry = self.cache_dir / digest[:24]
        svg_path, meta_path = entry / "figure.svg", entry / "meta.json"
        if svg_path.is_file() and meta_path.is_file():
            meta = json.loads(meta_path.read_text())
            return FigureResult(spec, svg_path, meta["width_pt"], meta["height_pt"], digest, True)

        entry.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="psgw-fig-") as tmp:
            tmp_dir = Path(tmp)
            (tmp_dir / "fig.tex").write_text(self.preamble.source_for(spec.tikz), encoding="utf-8")
            env = dict(os.environ)
            env["TEXINPUTS"] = os.pathsep.join(str(d) for d in self.preamble.input_dirs) + os.pathsep
            try:
                r = subprocess.run(
                    ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "fig.tex"],
                    cwd=tmp_dir, env=env, capture_output=True, text=True, timeout=self.timeout,
                )
            except FileNotFoundError as e:
                raise FigureError("pdflatex not found") from e
            if r.returncode != 0 or not (tmp_dir / "fig.pdf").is_file():
                log = (tmp_dir / "fig.log").read_text(errors="replace") if (tmp_dir / "fig.log").is_file() else r.stdout
                tail = "\n".join(log.strip().splitlines()[-25:])
                where = spec.origin if spec.origin != "inline" else f"inline at {spec.src}"
                raise FigureError(f"{spec.key} ({where}): pdflatex failed\n{tail}")
            try:
                r = subprocess.run(["pdftocairo", "-svg", "fig.pdf", "fig.svg"], cwd=tmp_dir, capture_output=True, text=True, timeout=self.timeout)
            except FileNotFoundError as e:
                raise FigureError("pdftocairo not found") from e
            if r.returncode != 0 or not (tmp_dir / "fig.svg").is_file():
                raise FigureError(f"{spec.key}: pdftocairo failed: {r.stderr.strip()}")
            svg = (tmp_dir / "fig.svg").read_text(encoding="utf-8")
        w, h = svg_size(svg)
        if "<path" not in svg and "<use" not in svg:
            raise FigureError(f"{spec.key}: the SVG is empty")
        svg = prefix_svg_ids(svg, "f" + digest[:8])
        svg_path.write_text(svg, encoding="utf-8")
        meta_path.write_text(json.dumps({"width_pt": w, "height_pt": h, "key": spec.key, "stage": STAGE_VERSION}, indent=1))
        return FigureResult(spec, svg_path, w, h, digest, False)

    def render_all(self, specs: Iterable[FigureSpec], out_dir: Path | str | None = None) -> list[FigureResult]:
        """Render every spec; with ``out_dir``, also copy each SVG to ``<out_dir>/figures/<name>.svg``."""
        results = [self.render(s) for s in specs]
        names = [r.spec.name for r in results]
        if len(set(names)) != len(names):
            raise FigureError("two pictures would write the same file: " + ", ".join(sorted({n for n in names if names.count(n) > 1})))
        if out_dir is not None:
            dest = Path(out_dir) / "figures"
            dest.mkdir(parents=True, exist_ok=True)
            for r in results:
                shutil.copyfile(r.svg, dest / f"{r.spec.name}.svg")
        return results


# --------------------------------------------------------------------------------------
# HTML for the page contract (design 5.6)
# --------------------------------------------------------------------------------------


def figure_body_html(results: Sequence[FigureResult], inline: dict[str, str] | None = None) -> str:
    """The pictures of one float as markup for the inside of ``<figure>``.

    Each picture is an ``<img>`` of ``figures/<name>.svg`` carrying its natural size in points as
    ``data-w`` and ``data-h`` (so the stylesheet can scale it to the article column) and
    ``data-fit`` / ``data-sideways`` when the PDF scaled it or turned it. The alt text is empty on
    purpose: the reader never invents text, and the caption is the figure's own description.
    """
    parts = []
    for r in results:
        attrs = f'class="figure-svg" src="{r.href}" alt="" data-w="{r.width_pt:g}" data-h="{r.height_pt:g}"'
        if r.spec.fit_width:
            attrs += ' data-fit="width"'
        if r.spec.sideways:
            attrs += ' data-sideways="1"'
        parts.append(f"<img {attrs}>")
    return "\n".join(parts)


def stage_report(results: Sequence[FigureResult]) -> dict:
    """The figure stage's entry for ``build.json``."""
    return {
        "stage": STAGE_VERSION,
        "figures": len(results),
        "compiled": sum(1 for r in results if not r.cached),
        "cached": sum(1 for r in results if r.cached),
        "files": {r.spec.name: {"width_pt": r.width_pt, "height_pt": r.height_pt, "digest": r.digest[:16]} for r in results},
    }


# --------------------------------------------------------------------------------------
# Stand-alone command
# --------------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m psgw_reader.figures", description="Compile a writeup's TikZ pictures to SVG.")
    ap.add_argument("tex", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="output directory (figures/ is created inside)")
    ap.add_argument("--cache", type=Path, default=None, help="cache directory (default: <out>/.cache)")
    args = ap.parse_args(argv)
    tex = args.tex.resolve()
    text = tex.read_text(encoding="utf-8")
    pre = Preamble.from_document(tex, text)
    specs = find_figures(text, tex.parent)
    stage = FigureStage(pre, args.cache or args.out / ".cache")
    try:
        results = stage.render_all(specs, args.out)
    except FigureError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    rep = stage_report(results)
    (args.out / "figures").mkdir(parents=True, exist_ok=True)
    for r in results:
        print(f"{r.spec.name}.svg  {r.width_pt:.1f} x {r.height_pt:.1f} pt  {'cached' if r.cached else 'compiled'}")
    print(f"{rep['figures']} figures ({rep['compiled']} compiled, {rep['cached']} cached)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
