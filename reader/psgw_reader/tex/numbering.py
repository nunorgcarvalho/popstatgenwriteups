"""LaTeX's counters for sections, equations, figures and tables, as the document sets them up.

The rules followed are those of the ``article`` class with the document's own changes:
``\\numberwithin{equation}{section}`` (equations 1.5, reset per section), ``\\setcounter``,
``subequations`` (the block's own number on the parent, letters on its lines), and the
``\\appendixsections`` command of ``config.sty`` (sections A, B, ...; equations, figures and
tables A1, A2, ..., restarting in every appendix). Every number is checked against the ``.aux``
afterwards (fidelity check F3), so a rule that diverges from LaTeX cannot go unnoticed.
"""

from __future__ import annotations


def alph(n: int) -> str:
    return "abcdefghijklmnopqrstuvwxyz"[n - 1] if 1 <= n <= 26 else f"?{n}"


def Alph(n: int) -> str:
    return alph(n).upper()


class Numbering:
    def __init__(self, equation_within_section: bool = True) -> None:
        self.sec = [0, 0, 0]           # section, subsection, subsubsection
        self.appendix = False
        self.equation_within_section = equation_within_section
        self.eq = 0
        self.fig = 0
        self.tab = 0
        self.sub_parent: str | None = None   # number of the enclosing subequations block
        self.sub_n = 0

    # -- sections ---------------------------------------------------------------------------

    def thesection(self) -> str:
        return Alph(self.sec[0]) if self.appendix else str(self.sec[0])

    def step_section(self, level: int) -> str:
        """Step the counter of a numbered heading (level 1 to 3) and return its number."""
        self.sec[level - 1] += 1
        for k in range(level, 3):
            self.sec[k] = 0
        if level == 1:
            if self.equation_within_section or self.appendix:
                self.eq = 0
            if self.appendix:
                self.fig = 0
                self.tab = 0
        parts = [self.thesection()] + [str(x) for x in self.sec[1:level]]
        return ".".join(parts)

    def set_counter(self, name: str, value: int) -> None:
        if name == "section":
            self.sec[0] = value
        elif name == "subsection":
            self.sec[1] = value
        elif name == "subsubsection":
            self.sec[2] = value
        elif name == "equation":
            self.eq = value
        elif name == "figure":
            self.fig = value
        elif name == "table":
            self.tab = value
        else:
            raise KeyError(name)

    def start_appendix(self) -> None:
        """``\\appendix`` (as called by ``\\appendixsections``): sections restart at A."""
        self.appendix = True
        self.sec = [0, 0, 0]

    # -- equations --------------------------------------------------------------------------

    def _main_equation(self) -> str:
        self.eq += 1
        if self.appendix:
            return f"{self.thesection()}{self.eq}"
        if self.equation_within_section:
            return f"{self.thesection()}.{self.eq}"
        return str(self.eq)

    def next_equation(self) -> str:
        if self.sub_parent is not None:
            self.sub_n += 1
            return self.sub_parent + alph(self.sub_n)
        return self._main_equation()

    def begin_subequations(self) -> str:
        self.sub_parent = self._main_equation()
        self.sub_n = 0
        return self.sub_parent

    def end_subequations(self) -> None:
        self.sub_parent = None
        self.sub_n = 0

    # -- floats -----------------------------------------------------------------------------

    def next_float(self, kind: str) -> str:
        if kind == "figure":
            self.fig += 1
            n = self.fig
        else:
            self.tab += 1
            n = self.tab
        return f"{self.thesection()}{n}" if self.appendix else str(n)
