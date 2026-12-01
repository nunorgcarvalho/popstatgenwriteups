"""Tables (reader_design.md, section 4.6): ``tabular`` and ``longtable`` to HTML.

``parse_table`` reads the environment's column specification and body into a structural model
(:class:`Table`) without interpreting the cells: each cell keeps its TeX and its character range
in the source, and the converter's inline renderer turns it into HTML when the table is emitted
(``table_html(table, render_cell)``). That keeps the cell text typeset by the same code as the
prose (KaTeX for math, the document's macros for the rest) and keeps this module independent of
it.

What it understands, from the document's inventory (design 4.2): column specs with
``l c r p{} m{} b{} | @{} >{} <{} *{n}{}``; ``\\hline``, ``\\cline`` and the booktabs rules;
``\\endhead``, ``\\endfirsthead``, ``\\endfoot``, ``\\endlastfoot`` for ``longtable``;
``\\multicolumn``; row separators ``\\\\`` and ``\\\\[len]`` that are not inside a nested
environment or a brace group; and the settings a float sets in front of its table
(``\\arraystretch``, ``\\tabcolsep``, a size declaration). A construct outside this table raises
:class:`TableError` with the character offset; nothing is dropped silently (rule F2).

Mapping to HTML (the page contract, 5.6, only fixes ``<table>`` inside ``<figure>``; the class
names below are this stage's own and are documented in :data:`TABLE_CSS`):

* ``p{w}`` widths become relative column widths: ``w`` over the text width (15.92 cm for the
  document's A4, 1 in margins; ``textwidth_cm`` overrides), as a ``<col>`` percentage;
* ``|`` and ``\\hline`` become rules (``rc-bl``, ``rc-br``, ``rc-rule-above``, ``rc-rule-below``);
* ``\\footnotesize`` and the other size declarations become a size class;
* the head rows of a ``longtable`` become ``<thead>`` (one copy, not one per page).
"""

from __future__ import annotations

import dataclasses
import html
import re
from typing import Callable, Iterator, Sequence

from ._texscan import (
    TexScanError,
    blank_comments,
    iter_envs,
    match_brace,
    read_group,
    read_optional,
    skip_space,
    split_top_level,
)

TABLE_ENVS = ("tabular", "longtable")
TEXTWIDTH_CM = 15.92  # a4paper with margin=1in, as config.sty sets


class TableError(ValueError):
    """A table construct the converter does not support, or a malformed table."""


# --------------------------------------------------------------------------------------
# The model
# --------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class Column:
    align: str  # 'l', 'c', 'r', or 'p' (a paragraph column; its text alignment is `text_align`)
    width_frac: float | None = None  # of the text width, for p columns
    text_align: str = "l"  # for p columns: 'l' (ragged right), 'r', 'c', or 'j' (justified, the p default)
    bold: bool = False
    bar_left: int = 0  # number of '|' before the column
    bar_right: int = 0  # number of '|' after the LAST column only
    trim_left: bool = False  # an @{} removed the padding on this side
    trim_right: bool = False


@dataclasses.dataclass(frozen=True)
class Cell:
    tex: str  # stripped TeX of the cell (for a multicolumn, the content argument)
    src: tuple[int, int]  # character range of ``tex`` in the source
    span: int = 1
    column: Column | None = None  # for a multicolumn: its own one-column spec; else the column's
    node: object = None  # when built from the converter's tree: the cell node, handed to render_cell


@dataclasses.dataclass(frozen=True)
class Row:
    cells: tuple[Cell, ...]
    rules_above: int = 0  # \hline count directly above this row
    rule_below: int = 0  # \hline count after the last row of a block (set on the last row only)


@dataclasses.dataclass(frozen=True)
class Table:
    env: str  # 'tabular' or 'longtable'
    columns: tuple[Column, ...]
    head: tuple[Row, ...]  # longtable head rows (the first head if \endfirsthead is used)
    body: tuple[Row, ...]
    src: tuple[int, int] = (0, 0)  # the whole environment in the source
    position: str | None = None  # [t], [b], [c] of a tabular
    arraystretch: float | None = None
    tabcolsep_pt: float | None = None
    size: str | None = None  # 'footnotesize', ...
    macros: tuple[str, ...] = ()  # \newcommand definitions found in front of the table in its group
    label: str | None = None  # of the enclosing table float, if any

    @property
    def n_cols(self) -> int:
        return len(self.columns)

    @property
    def n_rows(self) -> int:
        """Rows of the table as typeset once (head rows counted once)."""
        return len(self.head) + len(self.body)

    @property
    def rows(self) -> tuple[Row, ...]:
        return self.head + self.body


# --------------------------------------------------------------------------------------
# Column specifications
# --------------------------------------------------------------------------------------

_LEN = re.compile(r"^\s*(-?[\d.]+)\s*(cm|mm|pt|in|em|ex)?\s*$")
_TO_CM = {"cm": 1.0, "mm": 0.1, "pt": 2.54 / 72.27, "in": 2.54, "em": 0.35, "ex": 0.16}


def length_cm(s: str, textwidth_cm: float = TEXTWIDTH_CM) -> float:
    """A TeX length in cm. ``0.5\\linewidth`` and ``\\textwidth`` are fractions of the text width."""
    s = s.strip()
    m = re.match(r"^(-?[\d.]*)\s*\\(?:linewidth|textwidth|columnwidth)$", s)
    if m:
        return (float(m.group(1)) if m.group(1) not in ("", "-") else 1.0) * textwidth_cm
    m = _LEN.match(s)
    if not m or m.group(2) is None:
        raise TableError(f"unsupported length {s!r}")
    return float(m.group(1)) * _TO_CM[m.group(2)]


_PRE_ALIGN = {"raggedright": "l", "raggedleft": "r", "centering": "c"}


def _prefix_effect(arg: str, where: int) -> dict:
    """Interpret the ``>{...}`` of a column: alignment and bold; anything else is an error."""
    eff: dict = {}
    for cmd in re.findall(r"\\([A-Za-z]+)", arg):
        if cmd in _PRE_ALIGN:
            eff["text_align"] = _PRE_ALIGN[cmd]
        elif cmd == "bfseries":
            eff["bold"] = True
        elif cmd in ("arraybackslash", "centering"):
            pass
        else:
            raise TableError(f"unsupported \\{cmd} in a column prefix (offset {where})")
    rest = re.sub(r"\\[A-Za-z]+", "", arg).strip()
    if rest:
        raise TableError(f"unsupported text {rest!r} in a column prefix (offset {where})")
    return eff


def parse_colspec(spec: str, base: int = 0, textwidth_cm: float = TEXTWIDTH_CM) -> tuple[Column, ...]:
    """Parse a column specification such as ``@{}>{\\raggedright\\arraybackslash}p{3cm} c|c@{}``."""
    cols: list[Column] = []
    bars = 0
    trim_next = False
    eff: dict = {}
    i, n = 0, len(spec)

    def add(align: str, width_frac: float | None = None) -> None:
        nonlocal bars, trim_next, eff
        if align == "p":
            text_align = eff.get("text_align", "j")  # a bare p column is justified
        else:
            text_align = "l"
        cols.append(
            Column(align, width_frac, text_align, bool(eff.get("bold")), bar_left=bars, trim_left=trim_next)
        )
        bars, trim_next, eff = 0, False, {}

    while i < n:
        c = spec[i]
        if c.isspace():
            i += 1
        elif c == "|":
            bars += 1
            i += 1
        elif c in "lcr":
            add(c)
            i += 1
        elif c in "pmb":
            w, i = read_group(spec, i + 1)
            add("p", length_cm(w, textwidth_cm) / textwidth_cm)
        elif c == ">":
            arg, i = read_group(spec, i + 1)
            eff = _prefix_effect(arg, base + i)
        elif c == "<":
            arg, i = read_group(spec, i + 1)
            if arg.strip():
                raise TableError(f"unsupported column suffix <{{{arg}}} (offset {base + i})")
        elif c in "@!":
            arg, i = read_group(spec, i + 1)
            if arg.strip():
                raise TableError(f"unsupported inter-column text {c}{{{arg}}} (offset {base + i})")
            if c == "@":  # @{} removes the padding on both sides of the gap
                if cols:
                    cols[-1] = dataclasses.replace(cols[-1], trim_right=True)
                trim_next = True
        elif c == "*":
            cnt, i = read_group(spec, i + 1)
            sub, i = read_group(spec, i)
            try:
                k = int(cnt)
            except ValueError:
                raise TableError(f"bad repeat count {cnt!r} in column spec (offset {base + i})") from None
            for _ in range(k):
                for col in parse_colspec(sub, base, textwidth_cm):
                    cols.append(dataclasses.replace(col, bar_left=col.bar_left + bars, trim_left=col.trim_left or trim_next))
                    bars, trim_next = 0, False
        else:
            raise TableError(f"unsupported column type {c!r} (offset {base + i})")
    if bars and cols:
        cols[-1] = dataclasses.replace(cols[-1], bar_right=bars)
    if not cols:
        raise TableError("empty column specification")
    return tuple(cols)


# --------------------------------------------------------------------------------------
# Bodies
# --------------------------------------------------------------------------------------

_RULES = {r"\hline": 1, r"\toprule": 1, r"\midrule": 1, r"\bottomrule": 1}
_BOUNDARIES = (r"\endfirsthead", r"\endhead", r"\endlastfoot", r"\endfoot")  # longest first where prefixes clash
_CLINE = re.compile(r"\\cline\s*\{[^}]*\}")


def _leading_commands(text: str, start: int) -> tuple[int, list[str]]:
    """Consume rule and boundary commands at the front of a cell's text; return (offset, commands)."""
    cmds: list[str] = []
    i = skip_space(text, start)
    while i < len(text) and text[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", text[i:])
        if not m:
            break
        w = m.group(0)
        if w in _RULES or w in _BOUNDARIES:
            cmds.append(w)
            i = skip_space(text, i + len(w))
        elif w == r"\cline":
            m2 = _CLINE.match(text, i)
            if not m2:
                break
            cmds.append(w)
            i = skip_space(text, m2.end())
        elif w == r"\addlinespace":
            i = skip_space(text, i + len(w))
            _, i = read_optional(text, i)
            i = skip_space(text, i)
        else:
            break
    return i, cmds


def parse_table(
    body: str,
    spec: str,
    env: str = "tabular",
    base: int = 0,
    textwidth_cm: float = TEXTWIDTH_CM,
    **fields,
) -> Table:
    """Parse a table's body (the text between its column spec and ``\\end``) into a :class:`Table`.

    ``base`` is the source offset of ``body[0]``; cell ranges are reported in source offsets.
    ``fields`` (``src``, ``position``, ``arraystretch``, ``tabcolsep_pt``, ``size``, ``macros``,
    ``label``) are passed to the :class:`Table`.
    """
    columns = parse_colspec(spec, base, textwidth_cm)
    ncols = len(columns)
    body = blank_comments(body)
    try:
        pieces = split_top_level(body, base)
    except TexScanError as e:
        raise TableError(f"malformed table body: {e}") from e

    head: list[Row] = []
    first_head: list[Row] | None = None
    rows: list[Row] = []
    cur_cells: list[Cell] = []
    cur_rules = 0  # \hline count seen since the last row ended
    col = 0

    def close_block(kind: str) -> None:
        """A boundary command: the rows so far form a head (or foot) block."""
        nonlocal rows, head, first_head, cur_rules
        block = rows
        rows = []
        if cur_rules and block:  # rules between the block's last row and the boundary belong under it
            block[-1] = dataclasses.replace(block[-1], rule_below=cur_rules)
        cur_rules = 0
        if kind == r"\endfirsthead":
            first_head = block
        elif kind == r"\endhead":
            head = block
        # \endfoot / \endlastfoot rows are page-break furniture, never part of the table's content

    for idx, (sep, a, b, text) in enumerate(pieces):
        start = 0
        if not cur_cells:
            start, cmds = _leading_commands(text, 0)
            for cmd in cmds:
                if cmd in _BOUNDARIES:
                    close_block(cmd)
                elif cmd == r"\cline":
                    pass
                else:
                    cur_rules += 1
        seg = text[start:]
        lead_ws = len(seg) - len(seg.lstrip())
        content = seg.strip()
        s_abs = a + start + lead_ws
        is_last_piece = idx == len(pieces) - 1
        if not content and not cur_cells and sep != "&" :
            # an empty piece: trailing commands after the last row, or a blank line before \\
            if is_last_piece:
                break
            if sep == "\\\\":
                rows.append(Row(cells=(), rules_above=cur_rules))
                cur_rules = 0
            continue
        cell, used = _build_cell(content, s_abs, columns, col, textwidth_cm)
        cur_cells.append(cell)
        col += used
        if sep == "&":
            continue
        # end of row (\\ or end of body)
        if col > ncols:
            raise TableError(f"row has {col} columns but the table has {ncols} (offset {s_abs})")
        rows.append(Row(cells=tuple(cur_cells), rules_above=cur_rules))
        cur_cells, cur_rules, col = [], 0, 0

    if cur_cells:  # the body ended without a final \\
        rows.append(Row(cells=tuple(cur_cells), rules_above=cur_rules))
        cur_rules = 0
    if cur_rules and rows:
        rows[-1] = dataclasses.replace(rows[-1], rule_below=cur_rules)
    rows = [r for r in rows if r.cells]
    head_rows = first_head if first_head is not None else head
    return Table(env=env, columns=columns, head=tuple(head_rows), body=tuple(rows), **fields)


_MULTICOL = re.compile(r"\\multicolumn\s*")


def _build_cell(content: str, s_abs: int, columns: Sequence[Column], col: int, textwidth_cm: float) -> tuple[Cell, int]:
    if col >= len(columns):
        raise TableError(f"more cells than columns (offset {s_abs})")
    m = _MULTICOL.match(content)
    if m:
        k_s, i = read_group(content, m.end())
        spec, i = read_group(content, i)
        k = int(k_s)
        j = skip_space(content, i)
        inner = match_brace(content, j)
        text = content[j + 1 : inner]
        if content[inner + 1 :].strip():
            raise TableError(f"text after a \\multicolumn cell (offset {s_abs})")
        sub = parse_colspec(spec, s_abs, textwidth_cm)
        if len(sub) != 1:
            raise TableError(f"\\multicolumn spec {spec!r} must describe one column (offset {s_abs})")
        lead = len(text) - len(text.lstrip())
        t = text.strip()
        a = s_abs + j + 1 + lead
        return Cell(t, (a, a + len(t)), span=k, column=sub[0]), k
    return Cell(content, (s_abs, s_abs + len(content)), 1, columns[col]), 1


# --------------------------------------------------------------------------------------
# Finding tables in a document
# --------------------------------------------------------------------------------------

_DEFINERS = re.compile(r"\\(?:newcommand|renewcommand|providecommand)\*?\s*")
_OPENERS = ("\\begin{floatcard}", "\\begingroup", "\\begin{table}", "\\begin{table*}", "\\begin{center}")
_CLOSERS = {"\\begin{floatcard}": "\\end{floatcard}", "\\begingroup": "\\endgroup", "\\begin{table}": "\\end{table}", "\\begin{table*}": "\\end{table*}", "\\begin{center}": "\\end{center}"}
_SIZES = ("tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large")


def _blank_definitions(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Blank out ``\\newcommand``-style definitions (offset-preserving); return their ranges."""
    out = list(text)
    ranges = []
    for m in _DEFINERS.finditer(text):
        if ranges and m.start() < ranges[-1][1]:
            continue  # inside a definition already taken (e.g. the \\renewcommand inside \\twoline's body)
        if re.match(r"\\(?:re)?newcommand\s*\{\\(?:arraystretch)\}", text[m.start():m.start() + 40]):
            continue  # a setting of the surrounding group, read by _settings_before, not a macro
        i = m.end()
        try:
            i = skip_space(text, i)
            if text[i] == "{":
                i = match_brace(text, i) + 1
            else:
                mm = re.match(r"\\[A-Za-z]+", text[i:])
                i += mm.end() if mm else 0
            _, i = read_optional(text, i)
            _, i = read_optional(text, i)
            i = skip_space(text, i)
            i = match_brace(text, i) + 1
        except TexScanError:
            continue
        ranges.append((m.start(), i))
    for a, b in ranges:
        out[a:b] = " " * (b - a)
    return "".join(out), ranges


def _settings_before(text: str, defs: list[tuple[int, int]], source: str, pos: int) -> dict:
    """What the group around a table sets before it: arraystretch, tabcolsep, size, macros."""
    best = -1
    for op in _OPENERS:
        o = text.rfind(op, 0, pos)
        if o < 0:
            continue
        c = text.rfind(_CLOSERS[op], o, pos)
        if c < 0:
            best = max(best, o)
    if best < 0:
        return {}
    region = text[best:pos]
    out: dict = {}
    stretch = list(re.finditer(r"\\renewcommand\s*\{\\arraystretch\}\s*\{([\d.]+)\}", region))
    if stretch:
        out["arraystretch"] = float(stretch[-1].group(1))
    sep = list(re.finditer(r"\\setlength\s*\{\\tabcolsep\}\s*\{([\d.]+)pt\}", region))
    if sep:
        out["tabcolsep_pt"] = float(sep[-1].group(1))
    for m in re.finditer(r"\\(" + "|".join(_SIZES) + r")(?![A-Za-z])", region):
        out["size"] = m.group(1)
    macros = [source[a:b] for a, b in defs if best <= a < pos]
    out["macros"] = tuple(m_ for m_ in macros if not re.match(r"\\renewcommand\s*\{\\arraystretch\}", m_))
    return out


def find_tables(tex_text: str, textwidth_cm: float = TEXTWIDTH_CM) -> list[Table]:
    """Every ``tabular`` and ``longtable`` of a document, outermost and in document order.

    Environments nested in a cell or inside a ``\\newcommand`` definition (the document's
    ``\\twoline`` header helper) are part of their cell or macro, not tables of their own.
    """
    blanked = blank_comments(tex_text)
    text, defs = _blank_definitions(blanked)
    floats = [(e.start, e.end, e.body_start, e.body_end) for e in iter_envs(text, "table", "table*")]
    tables: list[Table] = []
    for env in iter_envs(text, *TABLE_ENVS):
        i = env.body_start
        pos, i = read_optional(text, i)
        spec_start = skip_space(text, i)
        try:
            spec, j = read_group(text, i)
        except TexScanError as e:
            raise TableError(f"\\begin{{{env.name}}} at offset {env.start} has no column specification: {e}") from e
        label = None
        for fa, fb, ba, bb in floats:
            if fa <= env.start and env.end <= fb:
                m = re.search(r"\\label\s*\{([^}]*)\}", text[ba:bb])
                label = m.group(1).strip() if m else None
        settings = _settings_before(text, defs, tex_text, env.start)
        tables.append(
            parse_table(
                text[j : env.body_end],
                spec,
                env=env.name,
                base=j,
                textwidth_cm=textwidth_cm,
                src=(env.start, env.end),
                position=pos,
                label=label,
                **settings,
            )
        )
    return tables


# --------------------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------------------

TABLE_CSS = """\
/* Classes written by psgw_reader.tables; the interface's stylesheet (or the assembly) includes this. */
table.rc-table { border-collapse: collapse; margin: 0 auto; max-width: 100%; }
table.rc-table td, table.rc-table th { vertical-align: baseline; font-weight: inherit;
  padding: calc(var(--rc-arraystretch, 1) * 0.18em) var(--rc-tabcolsep, 6pt); }
table.rc-table .rc-l { text-align: left; } table.rc-table .rc-c { text-align: center; }
table.rc-table .rc-r { text-align: right; } table.rc-table .rc-j { text-align: justify; }
table.rc-table .rc-trim-l { padding-left: 0; } table.rc-table .rc-trim-r { padding-right: 0; }
table.rc-table .rc-bold { font-weight: bold; }
table.rc-table .rc-bl { border-left: 1px solid currentColor; } table.rc-table .rc-br { border-right: 1px solid currentColor; }
table.rc-table .rc-bl2 { border-left: 3px double currentColor; } table.rc-table .rc-br2 { border-right: 3px double currentColor; }
table.rc-table tr.rc-rule-above > * { border-top: 1px solid currentColor; }
table.rc-table tr.rc-rule-above2 > * { border-top: 3px double currentColor; }
table.rc-table tr.rc-rule-below > * { border-bottom: 1px solid currentColor; }
table.rc-table tr.rc-rule-below2 > * { border-bottom: 3px double currentColor; }
table.rc-table.rc-size-tiny { font-size: 0.5em; } table.rc-table.rc-size-scriptsize { font-size: 0.7em; }
table.rc-table.rc-size-footnotesize { font-size: 0.8em; } table.rc-table.rc-size-small { font-size: 0.9em; }
table.rc-table.rc-size-large { font-size: 1.2em; } table.rc-table.rc-size-Large { font-size: 1.44em; }
"""

_ALIGN_CLASS = {"l": "rc-l", "c": "rc-c", "r": "rc-r", "j": "rc-j"}


def _cell_classes(col: Column, is_last_col: bool) -> list[str]:
    cls = [_ALIGN_CLASS[col.text_align if col.align == "p" else col.align]]
    if col.bold:
        cls.append("rc-bold")
    if col.bar_left:
        cls.append("rc-bl2" if col.bar_left > 1 else "rc-bl")
    if col.bar_right:
        cls.append("rc-br2" if col.bar_right > 1 else "rc-br")
    if col.trim_left:
        cls.append("rc-trim-l")
    if col.trim_right:
        cls.append("rc-trim-r")
    return cls


def _default_render(content: object, src: tuple[int, int]) -> str:
    return html.escape(content if isinstance(content, str) else repr(content), quote=False)


def table_html(table: Table, render_cell: Callable[[object, tuple[int, int]], str] = _default_render) -> str:
    """The ``<table>`` element for a parsed table.

    ``render_cell(content, src)`` returns the cell's inner HTML; the converter passes its inline
    renderer, so a cell's math and macros are typeset exactly as in prose. ``content`` is the
    cell's TeX (a string) for a table parsed here, or the cell node for a table built from the
    converter's tree by :func:`table_from_node`. The default escapes the TeX, for tests and for
    tools that only need the structure.
    """
    classes = ["rc-table"] + ([f"rc-size-{table.size}"] if table.size else [])
    style = []
    if table.arraystretch is not None:
        style.append(f"--rc-arraystretch:{table.arraystretch:g}")
    if table.tabcolsep_pt is not None:
        style.append(f"--rc-tabcolsep:{table.tabcolsep_pt:g}pt")
    attrs = f'class="{" ".join(classes)}" data-env="{table.env}" data-rows="{table.n_rows}" data-cols="{table.n_cols}"'
    if style:
        attrs += f' style="{";".join(style)}"'
    out = [f"<table {attrs}>"]
    if any(c.width_frac is not None for c in table.columns):
        out.append("<colgroup>" + "".join(
            # --tw: the same width as a share of the text width, which the interface uses
            # where the text width is known (the article), as LaTeX sizes p columns.
            f'<col style="width:{c.width_frac * 100:.1f}%;--tw:{c.width_frac * 100:.1f}">'
            if c.width_frac is not None else "<col>" for c in table.columns
        ) + "</colgroup>")

    def render_rows(rows: Sequence[Row], tag: str) -> list[str]:
        res = []
        for r in rows:
            tr_cls = []
            if r.rules_above:
                tr_cls.append("rc-rule-above2" if r.rules_above > 1 else "rc-rule-above")
            if r.rule_below:
                tr_cls.append("rc-rule-below2" if r.rule_below > 1 else "rc-rule-below")
            res.append("<tr" + (f' class="{" ".join(tr_cls)}"' if tr_cls else "") + ">")
            ci = 0
            for cell in r.cells:
                col = cell.column or table.columns[ci]
                last = ci + cell.span >= len(table.columns)
                if cell.column is None:
                    cls = _cell_classes(col, last)
                else:  # a multicolumn carries its own spec; keep the grid's outer bars
                    cls = _cell_classes(col, last)
                span = f' colspan="{cell.span}"' if cell.span > 1 else ""
                scope = ' scope="col"' if tag == "th" else ""
                res.append(f'<{tag} class="{" ".join(cls)}"{span}{scope}>{render_cell(cell.node if cell.node is not None else cell.tex, cell.src)}</{tag}>')
                ci += cell.span
            res.append("</tr>")
        return res

    if table.head:
        out.append("<thead>")
        out += render_rows(table.head, "th")
        out.append("</thead>")
    out.append("<tbody>")
    out += render_rows(table.body, "td")
    out.append("</tbody></table>")
    return "\n".join(out)


# --------------------------------------------------------------------------------------
# From the converter's tree
# --------------------------------------------------------------------------------------


def _get(node, key, default=None):
    """Read an attribute from a tree node given either as a ``to_json`` dict or as a ``Node``."""
    if isinstance(node, dict):
        return node.get(key, default)
    return node.get(key, default)


def _children(node) -> list:
    return node.get("children", []) if isinstance(node, dict) else node.children


_JUSTIFY = {"left": "l", "center": "c", "right": "r", "justify": "j"}


def table_from_node(node, textwidth_cm: float = TEXTWIDTH_CM) -> Table:
    """A :class:`Table` from the converter's ``table`` node (design 4.3), for :func:`table_html`.

    Expected shape (``Node.to_json()`` form, or the ``Node`` itself): ``env``; ``columns``, a list
    of dicts with ``align`` (``left``, ``center``, ``right`` or ``justify``), ``width`` (a TeX
    length or None), ``rule_left`` and ``rule_right`` (counts of ``|``) and ``pre`` (the ``>{}``
    text); ``children``, the rows, each with ``rule_above`` and ``rule_below`` (bool or count) and
    ``children``, its cells; ``head_rows`` (the number of leading rows that are the longtable
    head); ``size`` and ``arraystretch``. Cell nodes are passed to ``render_cell`` unchanged.
    """
    spec_cols = list(_get(node, "columns", []))
    if not spec_cols:
        raise TableError("table node has no columns")
    cols = []
    for k, c in enumerate(spec_cols):
        frac = length_cm(c["width"], textwidth_cm) / textwidth_cm if c.get("width") else None
        ta = _JUSTIFY.get(c.get("align", "left"), "l")
        # A bar after a column is the next column's left bar, whichever way the converter records it.
        left = int(c.get("rule_left") or 0)
        if k and spec_cols[k - 1].get("rule_right") and not left:
            left = int(spec_cols[k - 1]["rule_right"])
        cols.append(
            Column(
                "p" if frac is not None else ta,
                frac,
                ta if frac is not None else "l",
                "bfseries" in (c.get("pre") or ""),
                bar_left=left,
                bar_right=int(c.get("rule_right") or 0) if k == len(spec_cols) - 1 else 0,
            )
        )
    rows = []
    for r in _children(node):
        cells = tuple(Cell("", tuple(_get(c, "src") or (0, 0)), 1, None, c) for c in _children(r))
        if sum(c.span for c in cells) > len(cols):
            raise TableError(f"row has {len(cells)} cells but the table has {len(cols)} columns")
        rows.append(Row(cells, int(bool(_get(r, "rule_above"))), int(bool(_get(r, "rule_below")))))
    n_head = int(_get(node, "head_rows", 0) or 0)
    return Table(
        env=_get(node, "env", "tabular"),
        columns=tuple(cols),
        head=tuple(rows[:n_head]),
        body=tuple(rows[n_head:]),
        src=tuple(_get(node, "src") or (0, 0)),
        arraystretch=_get(node, "arraystretch"),
        size=_get(node, "size"),
        tabcolsep_pt=_get(node, "tabcolsep_pt"),
    )
