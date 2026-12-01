"""The strict converter: LaTeX source to a tree whose nodes know their source ranges.

Every token of the source is *claimed* exactly once, either by a node (as content, markup, math
or a layout command with no web counterpart) or as a comment, a ``\\toagent`` note, or the
preamble. Fidelity check F1 is then a matter of confirming that nothing was left unclaimed and
that every claiming node is in the tree. A command or environment that is not in the tables
below stops the conversion with its line number (F2): nothing is silently dropped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .ir import Node, plain_text
from .lexer import Token, lex, line_of
from .mathsrc import analyze, strip_comments
from .numbering import Numbering


class TexError(Exception):
    """A construct the converter cannot handle, with the line it is on. ``check`` names the
    fidelity check it falls under (``F2`` for an unknown construct)."""

    def __init__(self, msg: str, line: int, check: str = "F2", path: str | None = None) -> None:
        self.msg = msg
        self.line = line
        self.check = check
        self.path = path
        where = f"{path}:{line}" if path else f"line {line}"
        super().__init__(f"{where}: {msg}")


class ConverterBug(Exception):
    """An internal inconsistency (a token claimed twice); never the document's fault."""


# ---------------------------------------------------------------------------------------------
# The tables of constructs
# ---------------------------------------------------------------------------------------------

SECTIONING = {"section": 1, "subsection": 2, "subsubsection": 3, "paragraph": 4}

# Inline formatting: command -> node type.
FORMAT = {"textbf": "strong", "emph": "emph", "textit": "emph", "texttt": "code",
          "textsuperscript": "sup", "sps": "sup"}
REF_COMMANDS = {"ref", "eqref", "assumptionid", "approximationid"}
CITE_COMMANDS = {"citep", "citet", "cite"}
NOTE_COMMANDS = {"todo", "question", "toself", "unsure", "comment"}
REVISION_COMMANDS = {"add": "add", "remove": "remove"}

# Control symbols and argument-free text commands -> the text they print.
SYMBOLS = {"%": "%", "&": "&", "#": "#", "_": "_", "$": "$", "{": "{", "}": "}",
           " ": " ", ",": "\u202f", "@": "", "-": "", "/": "", "ldots": "\u2026",
           "dots": "\u2026", "textendash": "\u2013", "textemdash": "\u2014"}

# Commands that change only the PDF's layout. They are claimed by their container (as
# ``layout``) and have no counterpart in the web page; value = number of mandatory arguments.
LAYOUT = {"clearpage": 0, "newpage": 0, "noindent": 0, "centering": 0, "raggedright": 0,
          "smallskip": 0, "medskip": 0, "bigskip": 0, "leavevmode": 0, "begingroup": 0,
          "endgroup": 0, "arraybackslash": 0, "vspace": 1, "hspace": 1, "setlength": 2,
          "bibliographystyle": 1, "linewidth": 0}
SIZES = {"tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large"}

DISPLAY_ENVS = {"equation": (True, False), "equation*": (False, False),
                "align": (True, True), "align*": (False, True)}
LIST_ENVS = {"itemize": False, "enumerate": True}
BOX_ENVS = {"assumption", "approximation"}
FLOAT_ENVS = {"figure": ("figure", False), "table": ("table", False),
              "sidewaysfigure": ("figure", True)}
TABLE_ENVS = {"tabular", "longtable"}
REVISION_ENVS = {"added": "add", "removed": "remove"}
BLOCK_ENVS = (set(LIST_ENVS) | BOX_ENVS | set(FLOAT_ENVS) | set(REVISION_ENVS)
              | {"floatcard", "tikzpicture", "longtable"})

# Commands that end the paragraph in progress; the block parser handles them.
BLOCK_STOPS = set(SECTIONING) | {"item", "related", "justification", "bundles", "caption",
                                 "maketitle", "bibliography", "appendixsections", "end",
                                 "makebox", "resizebox"}

TEXT_LIGATURES = [("---", "\u2014"), ("--", "\u2013"), ("``", "\u201c"), ("''", "\u201d"),
                  ("`", "\u2018"), ("'", "\u2019")]


def text_of(raw: str) -> str:
    for a, b in TEXT_LIGATURES:
        raw = raw.replace(a, b)
    return raw


@dataclass
class State:
    """What one conversion accumulates, shared with the sub-parsers that expand macros."""

    path: str | None = None
    numbering: Numbering = field(default_factory=Numbering)
    labels: dict[str, dict[str, Any]] = field(default_factory=dict)
    boxes: dict[str, Node] = field(default_factory=dict)
    refs: list[Node] = field(default_factory=list)
    displays: list[Node] = field(default_factory=list)
    inline_math: list[Node] = field(default_factory=list)
    user_macros: dict[str, tuple[int, str | None, str]] = field(default_factory=dict)
    cur_label: dict[str, Any] | None = None
    title: str | None = None
    date: str | None = None
    date_text: str = ""
    warnings: list[str] = field(default_factory=list)
    section_ids: int = 0


@dataclass
class Ctx:
    """Where the parser is: inside a float, a box, a list, a table cell, a group."""

    float: Node | None = None
    box: Node | None = None
    in_list: bool = False
    style: dict[str, Any] = field(default_factory=dict)

    def child(self, **kw: Any) -> "Ctx":
        c = Ctx(self.float, self.box, self.in_list, dict(self.style))
        for k, v in kw.items():
            setattr(c, k, v)
        return c


class Parser:
    def __init__(self, src: str, state: State | None = None, synthetic_line: int | None = None):
        self.src = src
        self.st = state or State()
        self.synthetic_line = synthetic_line
        self.toks: list[Token] = lex(src)
        n = len(self.toks)
        self.owner: list[Node | None] = [None] * n
        self.cat: list[str | None] = [None] * n
        self.i = 0
        self._preclaim_comments()

    # -- errors and claims ------------------------------------------------------------------

    def line(self, offset: int) -> int:
        if self.synthetic_line is not None:
            return self.synthetic_line
        return line_of(self.src, offset)

    def error(self, msg: str, tok: Token | None = None, check: str = "F2") -> TexError:
        tok = tok or self.peek_raw()
        off = tok.start if tok else len(self.src)
        return TexError(msg, self.line(off), check, self.st.path)

    def claim(self, k: int, node: Node | None, cat: str) -> None:
        if self.cat[k] is not None:
            t = self.toks[k]
            raise ConverterBug(f"token {t.value!r} at line {self.line(t.start)} claimed twice")
        self.owner[k] = node
        self.cat[k] = cat

    def _preclaim_comments(self) -> None:
        """Comments, and the end of line a comment swallows, are claimed up front."""
        for k, t in enumerate(self.toks):
            if t.kind == "comment":
                self.claim(k, None, "comment")
                if k + 1 < len(self.toks) and self.toks[k + 1].kind == "space":
                    self.claim(k + 1, None, "comment")

    # -- the cursor -------------------------------------------------------------------------

    def _skip_claimed(self) -> None:
        while self.i < len(self.toks) and self.cat[self.i] is not None:
            self.i += 1

    def peek_raw(self) -> Token | None:
        self._skip_claimed()
        return self.toks[self.i] if self.i < len(self.toks) else None

    def peek(self) -> Token | None:
        return self.peek_raw()

    def take(self, node: Node | None, cat: str) -> Token:
        t = self.peek_raw()
        if t is None:
            raise self.error("unexpected end of input", None, "parse")
        self.claim(self.i, node, cat)
        self.i += 1
        return t

    def skip_space(self, node: Node | None, cat: str = "space", par: bool = False) -> None:
        while True:
            t = self.peek()
            if t is None or not (t.kind == "space" or (par and t.kind == "par")):
                return
            self.take(node, cat)

    def peek_after_space(self) -> Token | None:
        """The next token after any plain white space, without consuming."""
        self._skip_claimed()
        j = self.i
        while j < len(self.toks) and (self.cat[j] is not None or self.toks[j].kind == "space"):
            j += 1
        return self.toks[j] if j < len(self.toks) else None

    # -- raw arguments ----------------------------------------------------------------------

    def raw_group(self, node: Node | None, cat: str = "markup") -> str:
        """A brace group's contents as source text (comments removed); all of it claimed."""
        self.skip_space(node, cat)
        t = self.peek()
        if t is None or t.kind != "bgroup":
            raise self.error("expected an argument in braces", t, "parse")
        start_k = self.i
        depth = 0
        k = self.i
        while k < len(self.toks):
            kind = self.toks[k].kind
            if self.cat[k] is None:
                if kind == "bgroup":
                    depth += 1
                elif kind == "egroup":
                    depth -= 1
                    if depth == 0:
                        break
            k += 1
        else:
            raise self.error("unbalanced braces", t, "parse")
        parts = []
        for j in range(start_k, k + 1):
            if self.cat[j] is None:
                self.claim(j, node, cat)
                if start_k < j < k:
                    parts.append(self.src[self.toks[j].start:self.toks[j].end])
        self.i = k + 1
        return "".join(parts)

    def raw_optional(self, node: Node | None, cat: str = "markup") -> str | None:
        """An optional ``[...]`` argument's text, or None when there is none."""
        t = self.peek_after_space()
        if t is None or t.kind != "lbrack":
            return None
        self.skip_space(node, cat)
        start_k = self.i
        depth = 0
        k = self.i + 1
        while k < len(self.toks):
            kind = self.toks[k].kind
            if self.cat[k] is None:
                if kind == "bgroup":
                    depth += 1
                elif kind == "egroup":
                    depth -= 1
                elif kind == "rbrack" and depth == 0:
                    break
            k += 1
        else:
            raise self.error("unclosed [", t, "parse")
        text = "".join(self.src[self.toks[j].start:self.toks[j].end]
                       for j in range(start_k + 1, k) if self.cat[j] is None)
        for j in range(start_k, k + 1):
            if self.cat[j] is None:
                self.claim(j, node, cat)
        self.i = k + 1
        return text

    def env_name_at(self, k: int) -> str | None:
        """The environment name of the ``\\begin``/``\\end`` token at index k."""
        j = k + 1
        name = []
        if j < len(self.toks) and self.toks[j].kind == "bgroup":
            j += 1
            while j < len(self.toks) and self.toks[j].kind != "egroup":
                name.append(self.toks[j].value)
                j += 1
            return "".join(name)
        return None

    def take_begin(self, node: Node | None, name: str, cat: str = "markup") -> None:
        t = self.take(node, cat)
        assert t.kind == "cs" and t.value == "begin"
        got = self.raw_group(node, cat)
        if got != name:
            raise ConverterBug(f"expected \\begin{{{name}}}, got {got}")

    def take_end(self, node: Node | None, name: str, cat: str = "markup") -> None:
        t = self.peek()
        if t is None or t.kind != "cs" or t.value != "end":
            raise self.error(f"expected \\end{{{name}}}", t, "parse")
        got = self.env_name_at(self.i)
        if got != name:
            raise self.error(f"\\end{{{got}}} does not match \\begin{{{name}}}", t, "parse")
        self.take(node, cat)
        self.raw_group(node, cat)

    def find_env_end(self, name: str) -> int:
        """Index of the ``\\end{name}`` token closing the environment just begun."""
        depth = 1
        k = self.i
        while k < len(self.toks):
            t = self.toks[k]
            if self.cat[k] is None and t.kind == "cs" and t.value in ("begin", "end"):
                if self.env_name_at(k) == name:
                    depth += 1 if t.value == "begin" else -1
                    if depth == 0:
                        return k
            k += 1
        raise self.error(f"\\begin{{{name}}} is never closed", None, "parse")

    def claim_raw_until(self, k_end: int, node: Node, cat: str) -> str:
        """Claim every unclaimed token before index k_end; return their source text with
        comments removed."""
        parts = []
        for j in range(self.i, k_end):
            if self.cat[j] is None:
                self.claim(j, node, cat)
                parts.append(self.src[self.toks[j].start:self.toks[j].end])
        self.i = k_end
        return "".join(parts)

    # =========================================================================================
    # The document
    # =========================================================================================

    def parse_document(self) -> Node:
        root = Node("document")
        begin_k = end_k = None
        for k, t in enumerate(self.toks):
            if self.cat[k] is None and t.kind == "cs" and t.value in ("begin", "end"):
                if self.env_name_at(k) == "document":
                    if t.value == "begin" and begin_k is None:
                        begin_k = k
                    elif t.value == "end":
                        end_k = k
        if begin_k is None or end_k is None:
            raise TexError("no \\begin{document} ... \\end{document}", 1, "parse", self.st.path)
        self._read_preamble(self.src[:self.toks[begin_k].start])
        for k in range(0, begin_k):
            if self.cat[k] is None:
                self.claim(k, None, "preamble")
        self.i = begin_k
        self.take_begin(None, "document", "preamble")
        blocks = self.parse_blocks(root, Ctx())
        t = self.peek()
        if t is None or t.kind != "cs" or t.value != "end" or self.i != end_k:
            raise self.error("unexpected \\end", t, "parse")
        for k in range(end_k, len(self.toks)):
            if self.cat[k] is None:
                self.claim(k, None, "preamble")
        self.i = len(self.toks)
        root.children = nest_sections(blocks)
        root["title"] = self.st.title
        root["date"] = self.st.date
        return root

    def _read_preamble(self, pre: str) -> None:
        pre_nc = strip_comments(pre)
        m = re.search(r"\\title\{([^{}]*)\}", pre_nc)
        self.st.title = m.group(1).strip() if m else None
        m = re.search(r"\\date\{([^{}]*)\}", pre_nc)
        self.st.date = m.group(1).strip() if m else None
        if self.st.date == "\\today":
            import datetime
            d = datetime.date.today()
            self.st.date_text = f"{d:%B} {d.day}, {d.year}"
        elif self.st.date:
            self.st.date_text = self.st.date
        self.st.numbering.equation_within_section = bool(
            re.search(r"\\numberwithin\{equation\}\{section\}", pre_nc))

    # =========================================================================================
    # Blocks
    # =========================================================================================

    def parse_blocks(self, container: Node, ctx: Ctx, stop_egroup: bool = False) -> list[Node]:
        """Block-level content until ``\\end``, an ``\\item`` (in a list), a closing brace
        (with ``stop_egroup``) or the end of input."""
        out: list[Node] = []
        while True:
            t = self.peek()
            if t is None:
                return out
            if t.kind in ("space", "par"):
                self.take(container, "space")
                continue
            if t.kind == "egroup" and stop_egroup:
                return out
            if t.kind == "cs":
                name = t.value
                if name == "end":
                    return out
                if name == "item":
                    if ctx.in_list:
                        return out
                    raise self.error("\\item outside a list", t)
                if name in SECTIONING:
                    out.append(self.parse_heading(container, ctx))
                    continue
                if name == "begin":
                    env = self.env_name_at(self.i)
                    if env in BLOCK_ENVS:
                        node = self.parse_block_env(env, container, ctx)
                        if node is not None:
                            out.extend(node if isinstance(node, list) else [node])
                        continue
                    if env in TABLE_ENVS:
                        out.append(self.parse_table(env, ctx))
                        continue
                if self.block_command(name, container, ctx, out):
                    continue
            p = self.parse_paragraph(container, ctx)
            if p.type != "empty":
                out.append(p)

    def block_command(self, name: str, container: Node, ctx: Ctx, out: list[Node]) -> bool:
        """Handle a command at block level; False when it starts a paragraph instead."""
        t = self.peek()
        if name in ("related", "justification", "bundles"):
            if ctx.box is None:
                raise self.error(f"\\{name} outside an assumption or approximation box", t)
            self.take(ctx.box, "markup")
            ctx.box[name] = self.parse_group_inline(ctx.box, ctx, allow_par=True,
                                                    allow_display=True)
            return True
        if name == "caption":
            if ctx.float is None:
                raise self.error("\\caption outside a float", t)
            fl = ctx.float
            self.take(fl, "markup")
            self.raw_optional(fl)
            fl["number"] = self.st.numbering.next_float(fl["kind"])
            self.st.cur_label = {"number": fl["number"], "type": fl["kind"], "node": fl}
            fl["caption"] = self.parse_group_inline(fl, ctx)
            return True
        if name == "label":
            self.parse_label(container)
            return True
        if name == "maketitle":
            node = Node("title", title=self.st.title, date=self.st.date,
                        date_text=self.st.date_text)
            self.take(node, "markup")
            out.append(node)
            return True
        if name == "bibliography":
            node = Node("bibliography")
            self.take(node, "markup")
            node["file"] = self.raw_group(node)
            out.append(node)
            return True
        if name == "appendixsections":
            self.take(container, "layout")
            self.st.numbering.start_appendix()
            return True
        if name == "makebox":
            node = Node("paragraph", role="makebox")
            self.take(node, "markup")
            node["width"] = self.raw_optional(node)
            node["pos"] = self.raw_optional(node)
            node.children = self.parse_group_inline(node, ctx)
            out.append(node)
            return True
        if name == "resizebox":
            self.take(container, "layout")
            self.raw_group(container, "layout")
            self.raw_group(container, "layout")
            self.skip_space(container)
            if self.peek() is None or self.peek().kind != "bgroup":
                raise self.error("expected {", self.peek(), "parse")
            self.take(container, "markup")              # {
            inner = self.parse_blocks(container, ctx, stop_egroup=True)
            self.take(container, "markup")              # }
            for n in inner:
                if n.type == "figure_body":
                    n["resize"] = True
            out.extend(inner)
            return True
        if name == "input":
            out.append(self.parse_input(container))
            return True
        if self.layout_command(name, container, ctx):
            return True
        return False

    def parse_input(self, container: Node) -> Node:
        node = Node("input")
        self.take(node, "markup")
        path = self.raw_group(node).strip()
        if path.endswith(".tikz"):
            node.type = "figure_body"
            node["source"] = "file"
            node["path"] = path
        elif path.split("/")[-1] in ("glossary.tex", "glossary"):
            node.type = "glossary"
            node["path"] = path
        else:
            raise self.error(f"\\input of {path!r}: only TikZ figures and the generated "
                             "glossary are supported")
        return node

    def layout_command(self, name: str, owner: Node, ctx: Ctx) -> bool:
        """Commands with no web counterpart, plus the in-document definitions. True when
        handled."""
        t = self.peek()
        if name == "setlength":
            self.take(owner, "layout")
            what = self.raw_group(owner, "layout").strip()
            value = self.raw_group(owner, "layout").strip()
            if what == "\\tabcolsep":
                m = re.fullmatch(r"([\d.]+)\s*pt", value)
                if m:
                    ctx.style["tabcolsep_pt"] = float(m.group(1))
            return True
        if name in LAYOUT:
            self.take(owner, "layout")
            if name in ("vspace", "hspace"):
                n = self.peek()
                if n is not None and n.kind == "text" and n.value == "*":
                    self.take(owner, "layout")
            for _ in range(LAYOUT[name]):
                self.raw_group(owner, "layout")
            return True
        if name in SIZES:
            self.take(owner, "layout")
            ctx.style["size"] = name
            return True
        if name == "setcounter":
            self.take(owner, "layout")
            counter = self.raw_group(owner, "layout").strip()
            value = self.raw_group(owner, "layout").strip()
            try:
                self.st.numbering.set_counter(counter, int(value))
            except (KeyError, ValueError):
                raise self.error(f"\\setcounter{{{counter}}}{{{value}}} is not supported", t)
            return True
        if name in ("renewcommand", "newcommand", "providecommand"):
            self.take(owner, "layout")
            star = self.peek()
            if star is not None and star.kind == "text" and star.value == "*":
                self.take(owner, "layout")
            self.skip_space(owner, "layout")
            nt = self.peek()
            if nt is not None and nt.kind == "bgroup":
                cname = self.raw_group(owner, "layout").strip()
            else:
                self.take(owner, "layout")
                cname = "\\" + nt.value
            nargs_s = self.raw_optional(owner, "layout")
            default = self.raw_optional(owner, "layout") if nargs_s else None
            body = self.raw_group(owner, "layout")
            if name == "renewcommand" and cname in ("\\arraystretch",):
                try:
                    ctx.style["arraystretch"] = float(body.strip())
                except ValueError:
                    raise self.error(f"\\arraystretch set to {body.strip()!r}", t)
                return True
            if name == "renewcommand":
                raise self.error(f"\\renewcommand{{{cname}}} is not supported (only "
                                 "\\arraystretch)", t)
            self.st.user_macros[cname.lstrip("\\")] = (int(nargs_s or 0), default, body)
            return True
        return False

    # -- headings ---------------------------------------------------------------------------

    def parse_heading(self, container: Node, ctx: Ctx) -> Node:
        t = self.peek()
        level = SECTIONING[t.value]
        node = Node("section", level=level)
        self.take(node, "markup")
        star = self.peek()
        starred = star is not None and star.kind == "text" and star.value == "*"
        if starred:
            self.take(node, "markup")
        self.raw_optional(node)
        node["title"] = self.parse_group_inline(node, ctx)
        if level <= 3 and not starred:
            node["number"] = self.st.numbering.step_section(level)
            self.st.cur_label = {"number": node["number"], "type": "section", "node": node}
        else:
            node["number"] = None
        node["appendix"] = self.st.numbering.appendix
        node["label"] = None
        # A label directly after the heading names it.
        nt = self.peek_after_space()
        if nt is not None and nt.kind == "cs" and nt.value == "label":
            self.skip_space(node)
            self.parse_label(node)
        if level == 4:
            # \paragraph's title is set run-in; the space after it is part of the heading.
            self.skip_space(node)
        return node

    def parse_label(self, owner: Node) -> None:
        t = self.take(owner, "markup")
        name = self.raw_group(owner).strip()
        cur = self.st.cur_label
        if cur is None:
            raise self.error(f"\\label{{{name}}} with nothing numbered before it", t, "F3")
        self.add_label(name, cur["number"], cur["type"], cur["node"], t)

    def add_label(self, name: str, number: str | None, typ: str, node: Node, tok: Token | None,
                  line: int | None = None) -> None:
        if name in self.st.labels:
            raise TexError(f"label {name!r} defined twice", line or self.line(tok.start),
                           "F3", self.st.path)
        self.st.labels[name] = {"number": number, "type": typ, "node": node}
        if typ in ("section", "figure", "table", "subequations") and node.get("label") is None:
            node["label"] = name
        node.attrs.setdefault("labels", [])
        if name not in node["labels"]:
            node["labels"].append(name)

    # -- block environments -----------------------------------------------------------------

    def parse_block_env(self, env: str, container: Node, ctx: Ctx):
        t = self.peek()
        if env in LIST_ENVS:
            return self.parse_list(env, ctx)
        if env in BOX_ENVS:
            return self.parse_box(env, ctx)
        if env in FLOAT_ENVS:
            return self.parse_float(env, ctx)
        if env in REVISION_ENVS:
            node = Node("revision", kind=REVISION_ENVS[env], block=True)
            self.take_begin(node, env)
            node.children = self.parse_blocks(node, ctx)
            self.take_end(node, env)
            return node
        if env == "floatcard":
            if ctx.float is None:
                raise self.error("floatcard outside a float", t)
            ctx.float["floatcard"] = True
            self.take_begin(ctx.float, env)
            inner = self.parse_blocks(ctx.float, ctx)
            self.take_end(ctx.float, env)
            return inner
        if env == "tikzpicture":
            node = Node("figure_body", source="inline")
            self.take_begin(node, env, "figure")
            k = self.find_env_end(env)
            body = self.claim_raw_until(k, node, "figure")
            self.take_end(node, env, "figure")
            node["tikz"] = "\\begin{tikzpicture}" + body + "\\end{tikzpicture}"
            return node
        if env == "longtable":
            return self.parse_table(env, ctx)
        raise self.error(f"unknown environment {env!r}", t)

    def parse_list(self, env: str, ctx: Ctx) -> Node:
        node = Node("list", ordered=LIST_ENVS[env])
        self.take_begin(node, env)
        node["options"] = self.raw_optional(node)
        sub = ctx.child(in_list=True)
        while True:
            self.skip_space(node, par=True)
            t = self.peek()
            if t is None:
                raise self.error(f"\\begin{{{env}}} is never closed", None, "parse")
            if t.kind == "cs" and t.value == "end":
                break
            if not (t.kind == "cs" and t.value == "item"):
                raise self.error(f"expected \\item in {env}", t, "parse")
            item = Node("item")
            self.take(item, "markup")
            item["mark"] = self.raw_optional(item)
            self.skip_space(item)
            item.children = self.parse_blocks(item, sub)
            node.children.append(item)
        self.take_end(node, env)
        return node

    def parse_box(self, env: str, ctx: Ctx) -> Node:
        node = Node("box", kind=env)
        t = self.peek()
        self.take_begin(node, env)
        node["id"] = self.raw_group(node).strip()
        node["name"] = self.parse_group_inline(node, ctx)
        for k in ("related", "justification", "bundles"):
            node[k] = None
        if node["id"] in self.st.boxes:
            raise self.error(f"box id {node['id']!r} used twice", t, "F4")
        self.st.boxes[node["id"]] = node
        node.children = self.parse_blocks(node, ctx.child(box=node))
        self.take_end(node, env)
        return node

    def parse_float(self, env: str, ctx: Ctx) -> Node:
        kind, sideways = FLOAT_ENVS[env]
        node = Node("float", kind=kind, sideways=sideways, number=None, label=None,
                    caption=None, floatcard=False)
        self.take_begin(node, env)
        node["placement"] = self.raw_optional(node)
        node.children = self.parse_blocks(node, ctx.child(float=node))
        self.take_end(node, env)
        return node

    # -- tables -----------------------------------------------------------------------------

    def parse_table(self, env: str, ctx: Ctx) -> Node:
        node = Node("table", env=env, size=ctx.style.get("size"),
                    arraystretch=ctx.style.get("arraystretch"),
                    tabcolsep_pt=ctx.style.get("tabcolsep_pt"))
        self.take_begin(node, env)
        node["pos"] = self.raw_optional(node)
        spec = self.raw_group(node)
        node["spec"] = spec
        node["columns"] = parse_colspec(spec)
        rows: list[Node] = []
        head_rows = 0
        rule_pending = False
        cell_ctx = ctx.child()
        while True:
            # Between rows: rules, \endhead, spacing.
            while True:
                self.skip_space(node, par=True)
                t = self.peek()
                if t is not None and t.kind == "cs" and t.value == "hline":
                    self.take(node, "markup")
                    if rows:
                        rows[-1]["rule_below"] = True
                    else:
                        rule_pending = True
                    continue
                if t is not None and t.kind == "cs" and t.value == "endhead":
                    self.take(node, "markup")
                    head_rows = len(rows)
                    continue
                break
            t = self.peek()
            if t is None:
                raise self.error(f"\\begin{{{env}}} is never closed", None, "parse")
            if t.kind == "cs" and t.value == "end" and self.env_name_at(self.i) == env:
                break
            row = Node("row", rule_above=rule_pending, rule_below=False)
            rule_pending = False
            while True:
                cell = Node("cell")
                cell.children = self.parse_inline(cell, cell_ctx, stops={"amp", "\\\\", "end"},
                                                  allow_display=False)
                row.children.append(cell)
                t = self.peek()
                if t is not None and t.kind == "amp":
                    self.take(row, "markup")
                    continue
                break
            t = self.peek()
            if t is not None and t.kind == "cs" and t.value == "\\":
                self.take(row, "markup")
                sp = self.raw_optional(row)
                if sp:
                    row["spacing"] = sp
            # A trailing empty row (white space before \end) is not a row.
            if not (len(row.children) == 1 and not row.children[0].children
                    and not row.children[0].attrs):
                rows.append(row)
            else:
                self.reassign(row, node)
                self.reassign(row.children[0], node)
        node.children = rows
        node["head_rows"] = head_rows
        self.take_end(node, env)
        return node

    def reassign(self, src_node: Node, dst: Node) -> None:
        for k, o in enumerate(self.owner):
            if o is src_node:
                self.owner[k] = dst

    # -- paragraphs -------------------------------------------------------------------------

    def parse_paragraph(self, container: Node, ctx: Ctx) -> Node:
        node = Node("paragraph")
        t = self.peek()
        node.children = self.parse_inline(node, ctx, stops={"par"}, allow_display=True)
        if not node.children:
            nt = self.peek()
            if nt is t:
                raise self.error("cannot parse this here", t, "parse")
            self.reassign(node, container)
            return Node("empty")
        return node

    def parse_group_inline(self, owner: Node, ctx: Ctx, allow_par: bool = False,
                           allow_display: bool = False) -> list[Node]:
        """A ``{...}`` argument parsed as inline content; the braces are owner's markup."""
        self.skip_space(owner)
        t = self.peek()
        if t is None or t.kind != "bgroup":
            raise self.error("expected an argument in braces", t, "parse")
        self.take(owner, "markup")
        stops = {"egroup"} if allow_par else {"egroup", "par_error"}
        children = self.parse_inline(owner, ctx, stops=stops, allow_display=allow_display,
                                     allow_par=allow_par)
        t = self.peek()
        if t is None or t.kind != "egroup":
            raise self.error("unclosed {", t, "parse")
        self.take(owner, "markup")
        return children

    # =========================================================================================
    # Inline content
    # =========================================================================================

    def parse_inline(self, owner: Node, ctx: Ctx, stops: set[str], allow_display: bool,
                     allow_par: bool = False) -> list[Node]:
        out: list[Node] = []
        text: Node | None = None

        def add_text(s: str, tok_cat: str = "content") -> None:
            nonlocal text
            if text is None:
                text = Node("text", text="")
                out.append(text)
            text["text"] += s
            self.take(text, tok_cat)

        def push(n: Node | None) -> None:
            nonlocal text
            if n is None:
                return
            text = None
            if n.type == "group":
                out.extend(n.children)
            else:
                out.append(n)

        while True:
            t = self.peek()
            if t is None:
                break
            k = t.kind
            if k == "par":
                if "par" in stops:
                    break
                if allow_par:
                    pb = Node("parbreak")
                    self.take(pb, "space")
                    push(pb)
                    continue
                raise self.error("blank line inside an argument", t, "parse")
            if k == "space":
                add_text(" ")
                continue
            if k == "text":
                add_text(text_of(t.value))
                continue
            if k == "tilde":
                add_text("\u00a0")
                continue
            if k == "lbrack" or (k == "rbrack" and "rbrack" not in stops):
                add_text(t.value)
                continue
            if k == "rbrack":
                break
            if k == "bgroup":
                g = Node("group")
                self.take(owner, "markup")
                g.children = self.parse_inline(owner, ctx.child(), stops={"egroup"},
                                               allow_display=False, allow_par=allow_par)
                nt = self.peek()
                if nt is None or nt.kind != "egroup":
                    raise self.error("unclosed {", t, "parse")
                self.take(owner, "markup")
                push(g)
                continue
            if k == "egroup":
                if "egroup" in stops:
                    break
                raise self.error("unmatched }", t, "parse")
            if k == "amp":
                if "amp" in stops:
                    break
                raise self.error("& outside a table", t, "parse")
            if k == "math":
                push(self.parse_inline_math())
                continue
            if k == "dmath":
                if not allow_display:
                    raise self.error("display math is not allowed here", t, "parse")
                push(self.parse_dollar_display())
                continue
            if k in ("sup", "sub", "hash"):
                raise self.error(f"{t.value!r} outside math", t, "parse")
            if k == "cs":
                name = t.value
                if name == "\\":
                    if "\\\\" in stops:
                        break
                    br = Node("linebreak")
                    self.take(br, "markup")
                    self.raw_optional(br)
                    push(br)
                    continue
                if name == "end":
                    break
                if name == "begin":
                    env = self.env_name_at(self.i)
                    if env in DISPLAY_ENVS:
                        if not allow_display:
                            raise self.error(f"{env} is not allowed here", t, "parse")
                        push(self.parse_display(env))
                        continue
                    if env == "subequations":
                        if not allow_display:
                            raise self.error("subequations is not allowed here", t, "parse")
                        push(self.parse_subequations(ctx))
                        continue
                    if env == "tabular":
                        push(self.parse_table(env, ctx))
                        continue
                    if env in BLOCK_ENVS:
                        if "par" in stops:
                            break
                        raise self.error(f"{env} is not allowed here", t, "parse")
                    raise self.error(f"unknown environment {env!r}", t)
                if name in BLOCK_STOPS:
                    if "par" in stops:
                        break
                    raise self.error(f"\\{name} is not allowed here", t, "parse")
                if name == "input":
                    if "par" in stops:
                        break
                    raise self.error("\\input is not allowed here", t, "parse")
                if name in SIZES:
                    # A size switch inside running text holds to the end of its group.
                    sz = Node("size", size=name)
                    self.take(sz, "markup")
                    self._eat_space_after_word(sz)
                    sz.children = self.parse_inline(sz, ctx, stops, allow_display, allow_par)
                    push(sz)
                    break
                push(self.parse_inline_command(owner, ctx, allow_par))
                continue
            raise ConverterBug(f"unhandled token kind {k}")
        return out

    def parse_inline_command(self, owner: Node, ctx: Ctx, allow_par: bool) -> Node | None:
        t = self.peek()
        name = t.value
        if name in FORMAT:
            node = Node(FORMAT[name])
            self.take(node, "markup")
            node.children = self.parse_group_inline(node, ctx, allow_par)
            return node
        if name in REF_COMMANDS:
            node = Node("ref", cmd=name)
            self.take(node, "markup")
            node["target"] = self.raw_group(node, "content").strip()
            self.st.refs.append(node)
            return node
        if name in CITE_COMMANDS:
            node = Node("cite", cmd=name)
            self.take(node, "markup")
            node["options"] = self.raw_optional(node)
            node["keys"] = [k.strip() for k in self.raw_group(node, "content").split(",")
                            if k.strip()]
            self.st.refs.append(node)
            return node
        if name in NOTE_COMMANDS:
            node = Node("note", kind={"unsure": "question", "comment": "toself"}.get(name, name),
                        cmd=name)
            self.take(node, "markup")
            node.children = self.parse_group_inline(node, ctx, allow_par=True)
            return node
        if name == "toagent":
            self.take(None, "toagent")
            self.raw_group(None, "toagent")
            return None
        if name in REVISION_COMMANDS:
            node = Node("revision", kind=REVISION_COMMANDS[name], block=False)
            self.take(node, "markup")
            node.children = self.parse_group_inline(node, ctx, allow_par)
            return node
        if name == "adds":
            node = Node("adds")
            self.take(node, "markup")
            node.children = self.parse_group_inline(node, ctx, allow_par)
            return node
        if name in SYMBOLS:
            node = Node("text", text=SYMBOLS[name])
            self.take(node, "content")
            if name.isalpha():
                self._eat_space_after_word(node)
            return node
        if name == "ith":
            node = Node("group")
            self.take(owner, "content")
            self._eat_space_after_word(owner)
            node.children = [Node("text", text="i"), Node("sup", [Node("text", text="th")])]
            return node
        if name == "today":
            node = Node("text", text=self.st.date_text)
            self.take(node, "content")
            return node
        if name == "label":
            self.parse_label(owner)
            return None
        if name == "hypertarget":
            node = Node("anchor")
            self.take(node, "markup")
            node["name"] = self.raw_group(node)
            node.children = self.parse_group_inline(node, ctx)
            return node
        if name in self.st.user_macros:
            return self.expand_macro(name, owner, ctx)
        if self.layout_command(name, owner, ctx):
            if name.isalpha():
                self._eat_space_after_word(owner, "layout")
            return None
        raise self.error(f"unknown command \\{name}", t)

    def _eat_space_after_word(self, owner: Node | None, cat: str = "markup") -> None:
        """TeX skips the spaces after a control word."""
        t = self.peek()
        if t is not None and t.kind == "space":
            self.take(owner, cat)

    # -- macros defined in the document -----------------------------------------------------

    def expand_macro(self, name: str, owner: Node, ctx: Ctx) -> Node:
        """A macro the document defines with ``\\newcommand``: its arguments are read here,
        substituted into its body, and the result converted by a sub-parser. The expansion
        has no source range of its own; the invocation is claimed by the ``macro`` node."""
        nargs, default, body = self.st.user_macros[name]
        t = self.peek()
        node = Node("macro", name=name)
        self.take(node, "markup")
        args: list[str] = []
        for a in range(nargs):
            if a == 0 and default is not None:
                opt = self.raw_optional(node)
                args.append(default if opt is None else opt)
            else:
                args.append(self.raw_group(node, "content"))
        text = re.sub(r"#([1-9])", lambda m: args[int(m.group(1)) - 1], body)
        sub = Parser(text, self.st, synthetic_line=self.line(t.start))
        children = sub.parse_inline(node, ctx, stops=set(), allow_display=False)
        sub.check_all_claimed()
        for c in children:
            for n in c.walk():
                n["_synthetic"] = True
        node.children = children
        return node

    def check_all_claimed(self) -> None:
        for k, c in enumerate(self.cat):
            if c is None:
                t = self.toks[k]
                raise self.error(f"text not converted: {t.value!r}", t, "F1")

    # =========================================================================================
    # Math
    # =========================================================================================

    def parse_inline_math(self) -> Node:
        node = Node("math")
        open_t = self.take(node, "markup")
        depth = 0
        k = self.i
        while k < len(self.toks):
            if self.cat[k] is None:
                kind = self.toks[k].kind
                if kind == "bgroup":
                    depth += 1
                elif kind == "egroup":
                    depth -= 1
                elif kind == "math" and depth == 0:
                    break
                elif kind == "par":
                    raise self.error("blank line inside $...$", open_t, "parse")
            k += 1
        else:
            raise self.error("unclosed $", open_t, "parse")
        tex = self.claim_raw_until(k, node, "math")
        self.take(node, "markup")
        node["tex"] = strip_comments(tex)
        _, refs = analyze(node["tex"], split_rows=False)
        node["refs"] = [{"cmd": r.cmd, "target": r.target} for r in refs]
        node["_line"] = self.line(open_t.start)
        self.st.inline_math.append(node)
        return node

    def parse_dollar_display(self) -> Node:
        node = Node("display", env="displaymath", numbered=False)
        open_t = self.take(node, "markup")
        k = self.i
        while k < len(self.toks):
            if self.cat[k] is None and self.toks[k].kind == "dmath":
                break
            k += 1
        else:
            raise self.error("unclosed $$", open_t, "parse")
        tex = self.claim_raw_until(k, node, "math")
        self.take(node, "markup")
        self._finish_display(node, tex, numbered=False, split=False, line=self.line(open_t.start))
        return node

    def parse_display(self, env: str) -> Node:
        numbered, split = DISPLAY_ENVS[env]
        node = Node("display", env=env, numbered=numbered)
        open_t = self.peek()
        self.take_begin(node, env)
        k = self.find_env_end(env)
        tex = self.claim_raw_until(k, node, "math")
        self.take_end(node, env)
        self._finish_display(node, tex, numbered=numbered, split=split,
                             line=self.line(open_t.start))
        return node

    def _finish_display(self, node: Node, tex: str, numbered: bool, split: bool,
                        line: int) -> None:
        rows, refs = analyze(tex, split_rows=split)
        node["_line"] = line
        node["refs"] = [{"cmd": r.cmd, "target": r.target} for r in refs]
        out_rows = []
        for r in rows:
            number = None
            if r.tag is not None:
                number = r.tag
            elif numbered and not r.notag:
                number = self.st.numbering.next_equation()
            if r.labels and number is None:
                raise TexError(f"\\label{{{r.labels[0]}}} on an unnumbered line", line, "F3",
                               self.st.path)
            row = {"tex": r.tex, "sep": r.sep, "number": number, "labels": r.labels}
            out_rows.append(row)
            for lab in r.labels:
                self.add_label(lab, number, "equation", node, None, line=line)
        node["rows"] = out_rows
        node["tex"] = "".join(r.tex + r.sep for r in rows)
        numbers = [r["number"] for r in out_rows if r["number"] is not None]
        node["multiline"] = len(numbers) > 1
        node["number"] = numbers[0] if len(numbers) == 1 else None
        node["label"] = next((lab for r in out_rows for lab in r["labels"]), None)
        node["group"] = self.st.numbering.sub_parent
        self.st.displays.append(node)

    def parse_subequations(self, ctx: Ctx) -> Node:
        node = Node("subequations")
        self.take_begin(node, "subequations")
        node["number"] = self.st.numbering.begin_subequations()
        node["label"] = None
        saved = self.st.cur_label
        self.st.cur_label = {"number": node["number"], "type": "subequations", "node": node}
        nt = self.peek_after_space()
        if nt is not None and nt.kind == "cs" and nt.value == "label":
            self.skip_space(node)
            self.parse_label(node)
        node.children = self.parse_inline(node, ctx, stops=set(), allow_display=True,
                                          allow_par=True)
        self.take_end(node, "subequations")
        self.st.numbering.end_subequations()
        self.st.cur_label = saved
        return node


# ---------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------

def parse_colspec(spec: str) -> list[dict[str, Any]]:
    """Columns of a tabular preamble: alignment, ``p{}`` width, and rules on either side."""
    toks = lex(spec)
    cols: list[dict[str, Any]] = []
    i = 0
    rule_left = 0
    pending_pre = None

    def group(i: int) -> tuple[str, int]:
        while toks[i].kind == "space":
            i += 1
        assert toks[i].kind == "bgroup"
        depth = 0
        j = i
        while True:
            if toks[j].kind == "bgroup":
                depth += 1
            elif toks[j].kind == "egroup":
                depth -= 1
                if depth == 0:
                    return spec[toks[i].end:toks[j].start], j + 1
            j += 1

    # Expand *{n}{...} first.
    while "*{" in spec:
        m = re.search(r"\*\{(\d+)\}", spec)
        if not m:
            break
        k = m.end()
        inner_toks = lex(spec, k)
        depth = 0
        for t in inner_toks:
            if t.kind == "bgroup":
                depth += 1
            elif t.kind == "egroup":
                depth -= 1
                if depth == 0:
                    inner = spec[k + 1:t.start]
                    spec = spec[:m.start()] + inner * int(m.group(1)) + spec[t.end:]
                    break
        toks = lex(spec)
    while i < len(toks):
        t = toks[i]
        v = t.value
        if t.kind == "space":
            i += 1
            continue
        if t.kind == "text":
            for ch in v:
                if ch in "lcr":
                    cols.append({"align": {"l": "left", "c": "center", "r": "right"}[ch],
                                 "width": None, "rule_left": rule_left, "pre": pending_pre})
                    rule_left = 0
                    pending_pre = None
                elif ch == "|":
                    if cols and rule_left == 0:
                        cols[-1]["rule_right"] = cols[-1].get("rule_right", 0) + 1
                    else:
                        rule_left += 1
                elif ch == "p" or ch == "m" or ch == "b":
                    width, i2 = group(i + 1)
                    cols.append({"align": "justify", "width": width.strip(),
                                 "rule_left": rule_left, "pre": pending_pre, "vpos": ch})
                    if pending_pre and "raggedright" in pending_pre:
                        cols[-1]["align"] = "left"
                    rule_left = 0
                    pending_pre = None
                    i = i2 - 1
                    break
                elif ch in ">@<!":
                    body, i2 = group(i + 1)
                    if ch == ">":
                        pending_pre = body
                    i = i2 - 1
                    break
                else:
                    raise ValueError(f"column type {ch!r}")
            i += 1
            continue
        if t.kind == "bgroup":
            raise ValueError("unexpected { in column specification")
        i += 1
    return cols


def nest_sections(blocks: list[Node]) -> list[Node]:
    """Turn the flat run of headings and blocks into nested sections."""
    root: list[Node] = []
    stack: list[Node] = []
    for b in blocks:
        if b.type == "empty":
            continue
        if b.type == "section":
            while stack and stack[-1]["level"] >= b["level"]:
                stack.pop()
            (stack[-1].children if stack else root).append(b)
            stack.append(b)
        else:
            (stack[-1].children if stack else root).append(b)
    return root


def strip_empty(nodes: list[Node]) -> list[Node]:
    return [n for n in nodes if n.type != "empty"]


# ---------------------------------------------------------------------------------------------
# Source ranges and coverage (F1)
# ---------------------------------------------------------------------------------------------

def finalize_sources(parser: Parser, root: Node) -> None:
    """Set every node's ``src`` to the span of the tokens it claimed and of its descendants."""
    lo: dict[int, int] = {}
    hi: dict[int, int] = {}
    for k, node in enumerate(parser.owner):
        if node is None:
            continue
        t = parser.toks[k]
        lo[node.nid] = min(lo.get(node.nid, t.start), t.start)
        hi[node.nid] = max(hi.get(node.nid, t.end), t.end)

    def visit(n: Node) -> tuple[int | None, int | None]:
        a, b = lo.get(n.nid), hi.get(n.nid)
        for c in list(n.subtrees()) + n.children:
            ca, cb = visit(c)
            if ca is not None:
                a = ca if a is None else min(a, ca)
                b = cb if b is None else max(b, cb)
        if n.get("_synthetic"):
            n.src = None
        else:
            n.src = [a, b] if a is not None else None
        return (a, b) if not n.get("_synthetic") else (None, None)

    visit(root)


# Categories of claimed source that the page does not show.
UNRENDERED = ("comment", "toagent", "preamble", "layout")


def coverage(parser: Parser, root: Node) -> dict[str, Any]:
    """Fidelity check F1. Every token must be claimed exactly once (double claims are refused
    as they happen), and every claiming node must be part of the tree. Returns the result with
    the ranges that are not shown in the page, by category."""
    in_tree = {n.nid for n in root.walk()}
    unclaimed, orphaned = [], []
    for k, t in enumerate(parser.toks):
        c = parser.cat[k]
        if c is None:
            unclaimed.append({"line": parser.line(t.start), "text": t.value[:40]})
        elif parser.owner[k] is not None and parser.owner[k].nid not in in_tree:
            orphaned.append({"line": parser.line(t.start), "text": t.value[:40]})
    by_cat: dict[str, dict[str, Any]] = {}
    cur = None
    for k, t in enumerate(parser.toks):
        c = parser.cat[k]
        # Merge contiguous tokens of one category into one range.
        if c in UNRENDERED:
            e = by_cat.setdefault(c, {"chars": 0, "ranges": []})
            e["chars"] += t.end - t.start
            if cur is not None and cur[0] == c and cur[2] == t.start:
                cur[2] = t.end
            else:
                cur = [c, t.start, t.end]
                e["ranges"].append(cur)
    for c, e in by_cat.items():
        e["ranges"] = [{"start": s, "end": en, "line": parser.line(s)}
                       for (_, s, en) in e["ranges"]]
        e["count"] = len(e["ranges"])
    total = len(parser.src)
    rendered = total - sum(e["chars"] for e in by_cat.values())
    return {"ok": not unclaimed and not orphaned, "unclaimed": unclaimed[:50],
            "orphaned": orphaned[:50], "n_unclaimed": len(unclaimed),
            "n_orphaned": len(orphaned), "chars_total": total,
            "chars_in_nodes": rendered, "not_rendered": by_cat}
