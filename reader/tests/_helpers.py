"""Shared test helpers: path setup and a synthetic writeup tree (no real .tex is ever copied)."""

import shutil
import sys
from pathlib import Path

READER = Path(__file__).resolve().parent.parent
if str(READER) not in sys.path:
    sys.path.insert(0, str(READER))

REPO = READER.parent
REAL_TEX = REPO / "writeups" / "statistical_genetics" / "relative_covariance" / "relative_covariance.tex"

have_latex = shutil.which("pdflatex") is not None and shutil.which("pdftocairo") is not None

SYNTH_CONFIG = r"""
\RequirePackage{amsmath}
\RequirePackage{xcolor}
\RequirePackage{tikz}
\usetikzlibrary{arrows.meta}
"""
SYNTH_MACROS = r"""
\newcommand{\VA}{V_{\mathrm{A}}}
"""

SYNTH_TIKZ_A = r"""\definecolor{synthblue}{HTML}{1F77B4}
\begin{tikzpicture}
  \node[draw, circle] (a) at (0,0) {$\VA$};
  \node[draw] (b) at (2,0) {$y$};
  \draw[-{Stealth}, synthblue] (a) -- (b);
\end{tikzpicture}
"""

SYNTH_TIKZ_B = r"""\begin{tikzpicture}
  \draw (0,0) rectangle (1,1);
\end{tikzpicture}"""


def make_writeup(root: Path) -> Path:
    """A tiny writeup directory: tex/ with config and macros, a figures/ file, a document."""
    (root / "tex").mkdir(parents=True)
    (root / "w" / "figures").mkdir(parents=True)
    (root / "tex" / "config.sty").write_text(SYNTH_CONFIG)
    (root / "tex" / "macros.sty").write_text(SYNTH_MACROS)
    (root / "w" / "figures" / "a.tikz").write_text(SYNTH_TIKZ_A)
    doc = r"""\documentclass[11pt]{article}
\makeatletter
\def\input@path{{../tex/}}
\makeatother
\usepackage{config}
\usepackage{macros}
\begin{document}
Text. % \begin{tikzpicture} this one is a comment \end{tikzpicture}
\begin{figure}[H]
  \begin{floatcard}
    \input{figures/a.tikz}
    \caption{One.}\label{fig:one}
  \end{floatcard}
\end{figure}
\begin{sidewaysfigure}
  \resizebox{\linewidth}{!}{\begin{tikzpicture}
    \draw (0,0) -- (1,1);
  \end{tikzpicture}}
  \caption{Two.}\label{fig:two}
\end{sidewaysfigure}
\begin{figure}
  \begin{tikzpicture}\draw (0,0) circle (1);\end{tikzpicture}
  \begin{tikzpicture}\draw (0,0) -- (3,0);\end{tikzpicture}
  \caption{Three, no label.}
\end{figure}
\end{document}
"""
    (root / "w" / "doc.tex").write_text(doc)
    return root / "w" / "doc.tex"
