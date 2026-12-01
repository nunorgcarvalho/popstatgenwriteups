"""Stage 1: run LaTeX on the document in a scratch directory, and read what it wrote.

``pdflatex`` and ``bibtex`` are called directly (as the repository's Makefile does), with the
output directory in the build cache, so the tracked PDF and the working tree are never touched.
The run is cached by the digest of its inputs.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Inputs:
    """The files a writeup is built from."""

    tex: Path
    tex_dir: Path | None          # the shared LaTeX configuration (config.sty, macros.sty)
    bib: Path | None
    figures: list[Path]
    others: list[Path]            # other files the document inputs (the generated glossary)

    @property
    def all_files(self) -> list[Path]:
        out = [self.tex]
        if self.tex_dir is not None:
            out += sorted(self.tex_dir.glob("*.sty"))
        if self.bib is not None:
            out.append(self.bib)
        return out + self.figures + self.others


def find_inputs(tex: Path, src: str | None = None) -> Inputs:
    tex = tex.resolve()
    src = src if src is not None else tex.read_text()
    doc_dir = tex.parent
    tex_dir = None
    m = re.search(r"\\def\\input@path\{\{([^}]*)\}", src)
    if m:
        cand = (doc_dir / m.group(1)).resolve()
        if cand.is_dir():
            tex_dir = cand
    bib = None
    m = re.search(r"^[^%\n]*\\bibliography\{([^}]*)\}", src, re.M)
    if m:
        cand = (doc_dir / (m.group(1) + ".bib")).resolve()
        if cand.exists():
            bib = cand
    figures = sorted({(doc_dir / p).resolve() for p in
                      re.findall(r"^[^%\n]*?\\input\{([^}]*\.tikz)\}", src, re.M)})
    figures = [f for f in figures if f.exists()]
    others = []
    for p in re.findall(r"^[^%\n]*?\\input\{([^}]*\.tex)\}", src, re.M):
        f = (doc_dir / p).resolve()
        if f.exists():
            others.append(f)
    return Inputs(tex, tex_dir, bib, figures, others)


def digest_files(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.name).encode())
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def file_digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@dataclass
class LatexRun:
    dir: Path
    aux: Path
    bbl: Path | None
    pdf: Path | None
    log: Path
    cached: bool


class LatexError(Exception):
    pass


def run_latex(inputs: Inputs, cache_root: Path, fresh: bool = False) -> LatexRun:
    """pdflatex, bibtex, pdflatex, pdflatex in ``cache_root/latex/<digest>``."""
    tex = inputs.tex
    stem = tex.stem
    key = digest_files(inputs.all_files)[:16]
    out = cache_root / "latex" / key
    aux = out / f"{stem}.aux"
    done = out / ".done"
    if done.exists() and not fresh:
        return LatexRun(out, aux, _maybe(out / f"{stem}.bbl"), _maybe(out / f"{stem}.pdf"),
                        out / f"{stem}.log", True)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    def pdflatex() -> None:
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error",
                            f"-output-directory={out}", tex.name],
                           cwd=tex.parent, capture_output=True, text=True)
        if r.returncode != 0:
            tail = "\n".join(r.stdout.splitlines()[-15:])
            raise LatexError(f"pdflatex failed on {tex.name} (exit {r.returncode}):\n{tail}")

    pdflatex()
    if inputs.bib is not None and "\\bibdata" in aux.read_text():
        # bibtex resolves \bibdata relative to where it runs; point it at the file itself.
        a = aux.read_text()
        a = re.sub(r"\\bibdata\{[^}]*\}",
                   lambda _: "\\bibdata{" + str(inputs.bib.with_suffix("")) + "}", a)
        aux.write_text(a)
        r = subprocess.run(["bibtex", stem], cwd=out, capture_output=True, text=True)
        if r.returncode not in (0, 1):     # 1 = warnings only
            raise LatexError(f"bibtex failed (exit {r.returncode}):\n{r.stdout[-2000:]}")
    pdflatex()
    pdflatex()
    done.write_text("ok\n")
    return LatexRun(out, aux, _maybe(out / f"{stem}.bbl"), _maybe(out / f"{stem}.pdf"),
                    out / f"{stem}.log", False)


def _maybe(p: Path) -> Path | None:
    return p if p.exists() else None


# -- reading the .aux -------------------------------------------------------------------------

def _brace_items(s: str, i: int, n: int) -> tuple[list[str], int]:
    """Read n consecutive brace groups starting at s[i]."""
    items = []
    for _ in range(n):
        while i < len(s) and s[i] in " \t":
            i += 1
        if i >= len(s) or s[i] != "{":
            break
        depth = 0
        j = i
        while j < len(s):
            if s[j] == "\\":
                j += 2
                continue
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        items.append(s[i + 1:j])
        i = j + 1
    return items, i


def read_aux(path: Path) -> dict:
    """Labels (name -> printed number) and citations (key -> number, year, authors) of an
    ``.aux`` written by pdflatex with hyperref and natbib."""
    text = path.read_text(errors="replace")
    labels: dict[str, str] = {}
    cites: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"\\newlabel\{([^}]*)\}", text):
        (outer,), _ = _brace_items(text, m.end(), 1)
        fields, _ = _brace_items(outer, 0, 5)
        if fields:
            labels[m.group(1)] = fields[0]
    for m in re.finditer(r"\\bibcite\{([^}]*)\}", text):
        (outer,), _ = _brace_items(text, m.end(), 1)
        fields, _ = _brace_items(outer, 0, 4)
        if fields:
            f = fields + [""] * (4 - len(fields))
            cites[m.group(1)] = {"number": f[0], "year": f[1],
                                 "short": f[2].strip("{}"), "long": f[3].strip("{}")}
    return {"labels": labels, "cites": cites}


def tool_path(name: str) -> str | None:
    return shutil.which(name)


def env_user() -> str:
    return os.environ.get("USER") or "user"
