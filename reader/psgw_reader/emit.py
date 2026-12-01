"""Stage 7: the tree to ``index.html``, following the page contract of the design (5.6).

The markup carries everything the interface's scripts need (ids, types, numbers, link targets)
so that scripts never parse TeX and never compute a number. Figures and the reference list are
left as hooks for the figure and citation stage (task T2); the glossary appendix as a hook for
the glossary layer (task T5).
"""

from __future__ import annotations

import html
import re
from typing import Any, Callable

from .tex.ir import Node, plain_text

# Hooks other stages fill in: (node, emitter) -> HTML string, or None to use the default.
FIGURE_RENDERER: Callable[[Node, "Emitter"], str | None] | None = None
BIBLIOGRAPHY_RENDERER: Callable[[Node, "Emitter"], str | None] | None = None
GLOSSARY_RENDERER: Callable[[Node, "Emitter"], str | None] | None = None

INLINE_TAGS = {"emph": "em", "strong": "strong", "code": "code", "sup": "sup"}
FLOAT_NAMES = {"figure": "Figure", "table": "Table"}     # LaTeX's \figurename, \tablename
BOX_NOTE_NAMES = {"related": "Related:", "justification": "Justification:",
                  "bundles": "Commonly bundled into:"}    # the words config.sty prints
# Punctuation that may not begin a line after inline math, or end one before it (Emitter.inline).
TRAILING_PUNCT = re.compile(r"[.,;:!?)\]\u2019\u201d]+")
LEADING_PUNCT = re.compile(r"[(\[\u2018\u201c]+$")
MAX_GLUED_BASES = 2


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def attr(s: Any) -> str:
    return html.escape(str(s), quote=True)


class Emitter:
    def __init__(self, math_html: dict[int, str], cites: dict[str, dict[str, str]],
                 figures: dict[tuple[int, int], Any] | None = None,
                 bib_entries: list[Any] | None = None):
        self.math = math_html
        self.cites = cites
        self.figures = figures or {}          # figure_body source range -> figures.FigureResult
        self.bib_entries = bib_entries        # bib.BibEntry list, from the .bbl
        self.citations = None
        if bib_entries:
            from .bib import Citations
            self.citations = Citations(bib_entries)
        self.ids: set[str] = set()
        self.paragraph_sections = 0
        self.warnings: list[str] = []
        # The ends of quoted stretches that verification items are anchored at (stage 5,
        # verification.edge_marks): node id -> where to write them.
        self.marks: dict[int, dict[str, Any]] = {}

    # -- ids --------------------------------------------------------------------------------

    def use_id(self, i: str) -> str:
        if i in self.ids:
            self.warnings.append(f"duplicate id {i!r}")
        self.ids.add(i)
        return i

    # -- blocks -----------------------------------------------------------------------------

    def blocks(self, nodes: list[Node]) -> str:
        return "".join(self.block(n) for n in nodes)

    def block(self, n: Node) -> str:
        m = getattr(self, "b_" + n.type, None)
        if m is not None:
            return m(n)
        # Inline content met at block level (rare): wrap it in a paragraph.
        return "<p>" + self.inline([n]) + "</p>"

    def b_document(self, n: Node) -> str:
        return self.blocks(n.children)

    def b_title(self, n: Node) -> str:
        out = '<header class="doc-head">'
        if n.get("title"):
            out += f'<h1 class="doc-title">{esc(n["title"])}</h1>'
        if n.get("date_text"):
            out += f'<p class="doc-date">{esc(n["date_text"])}</p>'
        return out + "</header>"

    def b_section(self, n: Node) -> str:
        level = n["level"]
        num = n.get("number")
        if n.get("label"):
            sid = n["label"]
        elif num is not None:
            sid = f"sec-{num}"
        else:
            self.paragraph_sections += 1
            sid = f"par-{self.paragraph_sections}"
        attrs = f'id="{attr(self.use_id(sid))}" data-type="section"'
        if num is not None:
            attrs += f' data-number="{attr(num)}"'
        cls = ["level-%d" % level]
        if n.get("appendix") and level == 1:
            cls.append("appendix")
        h = f"h{level + 1}"
        head = ""
        if num is not None:
            prefix = ' data-prefix="Appendix"' if "appendix" in cls else ""
            head = f'<span class="secnum"{prefix}>{esc(num)}</span> '
        title = self.inline(n["title"]).strip()
        return (f'<section {attrs} class="{" ".join(cls)}"><{h}>{head}'
                f'<span class="sectitle">{title}</span></{h}>' + self.blocks(n.children)
                + "</section>")

    def b_paragraph(self, n: Node) -> str:
        if n.get("role") == "makebox":
            pos = {"l": " pos-l", "r": " pos-r"}.get((n.get("pos") or "").strip(), "")
            return f'<div class="makebox{pos}">{self.inline(n.children).strip()}</div>'
        return self.flow(n.children)

    def flow(self, children: list[Node], first_cont: bool = False) -> str:
        """A LaTeX paragraph: runs of inline content as ``<p>``, displays between them, and
        the text after a display marked as a continuation (``<p class="cont">``)."""
        out: list[str] = []
        run: list[Node] = []
        cont = first_cont

        def flush() -> None:
            nonlocal run
            text = self.inline(run).strip()
            if text:
                out.append(f'<p class="cont">{text}</p>' if cont else f"<p>{text}</p>")
            run = []

        for c in children:
            if c.type in ("display", "subequations"):
                had_text = bool(self.inline(run).strip())
                flush()
                out.append(self.b_display(c) if c.type == "display" else self.b_subequations(c))
                cont = True if (had_text or cont or out) else cont
            elif c.type == "parbreak":
                flush()
                cont = False
            elif c.type == "table":
                flush()
                out.append(self.b_table(c))
                cont = True
            else:
                run.append(c)
        flush()
        return "".join(out)

    def b_display(self, n: Node) -> str:
        if n.nid in self.marks:
            from .verification import render_marked
            return render_marked(self, n, self.marks[n.nid], self._display)
        return self._display(n)

    def _display(self, n: Node) -> str:
        body = self.math.get(n.nid, f'<code class="tex">{esc(n["tex"])}</code>')
        attrs = 'class="display"'
        if not n.get("multiline") and n.get("number") is not None:
            did = n.get("label") or f"eq-{n['number']}"
            attrs += (f' id="{attr(self.use_id(did))}" data-type="equation"'
                      f' data-number="{attr(n["number"])}"')
            extra = [lab for r in n["rows"] for lab in r["labels"]][1:]
        else:
            attrs += ' data-type="equation"'
            extra = [lab for r in n["rows"] for lab in r["labels"][1:]]
            for r in n["rows"]:
                if r["number"] is not None:
                    self.use_id(r["labels"][0] if r["labels"] else f"eq-{r['number']}")
        if n.get("group"):
            attrs += f' data-group="{attr(n["group"])}"'
        attrs += f' data-tex="{attr(n["tex"])}"'
        anchors = "".join(f'<span id="{attr(self.use_id(a))}" class="anchor"></span>'
                          for a in extra)
        return f"<div {attrs}>{anchors}{body}</div>"

    def b_subequations(self, n: Node) -> str:
        sid = n.get("label") or f"eq-{n['number']}"
        return (f'<div class="subequations" id="{attr(self.use_id(sid))}" data-type="equation"'
                f' data-number="{attr(n["number"])}">' + self.flow(n.children, first_cont=True)
                + "</div>")

    def b_box(self, n: Node) -> str:
        kind = n["kind"]
        bid = f"{kind}.{n['id']}"
        out = (f'<aside class="box {kind}" id="{attr(self.use_id(bid))}" data-type="box"'
               f' data-box="{attr(n["id"])}"><div class="box-head">'
               f'<span class="box-id">[{esc(n["id"])}]</span> '
               f'<span class="box-name">{self.inline(n["name"]).strip()}</span></div>'
               f'<div class="box-body">{self.blocks(n.children)}</div>')
        for k in ("justification", "bundles", "related"):
            if n.get(k):
                out += (f'<div class="box-{k}"><span class="box-note-label">'
                        f'{esc(BOX_NOTE_NAMES[k])}</span> {self.flow(n[k])}</div>')
        return out + "</aside>"

    def b_list(self, n: Node) -> str:
        tag = "ol" if n["ordered"] else "ul"
        items = "".join(f"<li>{self.blocks(i.children)}</li>" for i in n.children)
        return f"<{tag}>{items}</{tag}>"

    def b_revision(self, n: Node) -> str:
        if n.get("block"):
            cls = "rev rev-add" if n["kind"] == "add" else "rev rev-del"
            return f'<div class="{cls}">{self.blocks(n.children)}</div>'
        return "<p>" + self.inline([n]) + "</p>"

    def b_float(self, n: Node) -> str:
        kind = n["kind"]
        cls = ["float", kind]
        if n.get("floatcard"):
            cls.append("floatcard")
        if n.get("sideways"):
            cls.append("sideways")
        attrs = f'class="{" ".join(cls)}" data-type="{kind}"'
        if n.get("label"):
            attrs += f' id="{attr(self.use_id(n["label"]))}"'
        elif n.get("number"):
            attrs += f' id="{attr(self.use_id(f"{kind}-{n["number"]}"))}"'
        if n.get("number"):
            attrs += f' data-number="{attr(n["number"])}"'
        body = self.blocks(n.children)
        cap = ""
        if n.get("caption") is not None:
            cap = (f'<figcaption><span class="caption-label">{FLOAT_NAMES[kind]} '
                   f'{esc(n["number"])}:</span> {self.inline(n["caption"]).strip()}</figcaption>')
        return f"<figure {attrs}>{body}{cap}</figure>"

    def b_figure_body(self, n: Node) -> str:
        if FIGURE_RENDERER is not None:
            r = FIGURE_RENDERER(n, self)
            if r is not None:
                return r
        r = self.figures.get(tuple(n.src)) if n.src else None
        if r is not None:
            from .figures import figure_body_html
            return figure_body_html([r])
        src = n.get("path") or "inline"
        cls = "figure-body pending" + (" resize" if n.get("resize") else "")
        return f'<div class="{cls}" data-source="{attr(src)}"></div>'

    def b_table(self, n: Node) -> str:
        # One table model for the reader: the figure and table stage's (tables.py), with the
        # cells typeset by this emitter's inline renderer.
        from .tables import table_from_node, table_html
        return table_html(table_from_node(n),
                          render_cell=lambda cell, _src: self.inline(cell.children).strip())

    def b_glossary(self, n: Node) -> str:
        if GLOSSARY_RENDERER is not None:
            r = GLOSSARY_RENDERER(n, self)
            if r is not None:
                return r
        return '<div class="glossary-appendix pending" data-source="glossary.yaml"></div>'

    def b_bibliography(self, n: Node) -> str:
        if BIBLIOGRAPHY_RENDERER is not None:
            r = BIBLIOGRAPHY_RENDERER(n, self)
            if r is not None:
                return r
        if self.bib_entries:
            from .bib import bibliography_html
            return bibliography_html(self.bib_entries)
        items = []
        for key, c in sorted(self.cites.items(), key=lambda kv: _num_key(kv[1]["number"])):
            who = (c.get("long") or c.get("short") or "").replace("~", " ")
            items.append(f'<li id="{attr(self.use_id("cite:" + key))}" value="{attr(c["number"])}"'
                         f' data-key="{attr(key)}">{esc(who)} ({esc(c.get("year", ""))})</li>')
        return f'<ol class="bibliography">{"".join(items)}</ol>'

    # -- inline -----------------------------------------------------------------------------

    def inline(self, nodes: list[Node]) -> str:
        parts = [self.inl(n) for n in nodes]
        # A browser may break a line between inline math and the punctuation right after it, or
        # after an opening bracket right before it, which TeX never does. Short formulas (at
        # most two of KaTeX's breakable pieces) are kept on one line with that punctuation; a
        # longer one keeps its own break points.
        for i, n in enumerate(nodes):
            if n.type != "math" or parts[i].count('class="base"') > MAX_GLUED_BASES:
                continue
            pre = LEADING_PUNCT.search(parts[i - 1]) if i > 0 else None
            post = TRAILING_PUNCT.match(parts[i + 1]) if i + 1 < len(parts) else None
            if not (pre or post):
                continue
            body = (pre.group(0) if pre else "") + parts[i] + (post.group(0) if post else "")
            parts[i] = f'<span class="mglue">{body}</span>'
            if pre:
                parts[i - 1] = parts[i - 1][:pre.start()]
            if post:
                parts[i + 1] = parts[i + 1][post.end():]
        return "".join(parts)

    def inl(self, n: Node) -> str:
        if n.nid in self.marks and n.type != "display":  # a display is marked by b_display
            from .verification import render_marked
            return render_marked(self, n, self.marks[n.nid], self._inl)
        return self._inl(n)

    def _inl(self, n: Node) -> str:
        t = n.type
        if t == "text":
            if n.get("terms"):            # terms marked by the glossary layer
                from .glossary import text_html
                return text_html(n, esc)
            return esc(n["text"])
        if t in INLINE_TAGS:
            out = f"<{INLINE_TAGS[t]}>{self.inline(n.children)}</{INLINE_TAGS[t]}>"
            if n.get("gloss_home"):       # the occurrence that introduces a glossary term
                from .glossary import home_html
                return home_html(n, out)
            return out
        if t == "math":
            body = self.math.get(n.nid, f'<code class="tex">{esc(n["tex"])}</code>')
            return f'<span class="math" data-tex="{attr(n["tex"])}">{body}</span>'
        if t == "ref":
            if "href" not in n.attrs:
                return f'<span class="ref unresolved">{esc(n["target"])}</span>'
            target = n["href"][1:]
            cls = "ref boxref" if n["ref_type"] == "box" else "ref"
            return (f'<a class="{cls}" href="{attr(n["href"])}" data-ref="{attr(target)}"'
                    f' data-ref-type="{n["ref_type"]}">{esc(n["text"])}</a>')
        if t == "cite":
            return self.cite(n)
        if t == "note":
            return f'<span class="note {n["kind"]}">{self.inline(n.children)}</span>'
        if t == "revision":
            tag = "ins" if n["kind"] == "add" else "del"
            return f'<{tag} class="rev">{self.inline(n.children)}</{tag}>'
        if t == "size":
            return f'<span class="size-{n["size"]}">{self.inline(n.children)}</span>'
        if t == "adds":
            return f'<span class="adds">{self.inline(n.children)}</span>'
        if t == "linebreak":
            return "<br>"
        if t == "parbreak":
            return "<br><br>"
        if t == "anchor":
            return f'<span id="{attr(self.use_id(n["name"]))}">{self.inline(n.children)}</span>'
        if t in ("macro", "group"):
            return self.inline(n.children)
        if t == "table":
            return self.b_table(n)
        if t in ("display", "subequations"):
            return self.block(n)
        raise ValueError(f"cannot emit inline node {t}")

    def cite(self, n: Node) -> str:
        if self.citations is not None:
            from .bib import cite_node, citation_html
            return citation_html(cite_node(self.citations, n))
        entries = n.get("entries") or []
        links = [
            (f'<a class="ref" href="#cite:{attr(e["key"])}" data-ref="cite:{attr(e["key"])}"'
             f' data-ref-type="cite">{esc(e["number"])}</a>') for e in entries]
        nums = compress([_num_key(e["number"]) for e in entries], links)
        if n["cmd"] == "citet":
            # natbib's \citet: Author [n] for each key.
            return ", ".join(f'{esc(e["short"].replace("~", chr(160)))} [{lk}]'
                             for e, lk in zip(entries, links))
        return "[" + nums + "]"


def _num_key(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        return 10 ** 9


def compress(nums: list[int], links: list[str]) -> str:
    """natbib's sort&compress: sorted, runs of three or more as a range (1–3)."""
    pairs = sorted(zip(nums, links))
    out: list[str] = []
    i = 0
    while i < len(pairs):
        j = i
        while j + 1 < len(pairs) and pairs[j + 1][0] == pairs[j][0] + 1:
            j += 1
        if j - i >= 2:
            out.append(pairs[i][1] + "–" + pairs[j][1])
        else:
            out.extend(p[1] for p in pairs[i:j + 1])
        i = j + 1
    return ", ".join(out)
