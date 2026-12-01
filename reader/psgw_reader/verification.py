"""Stage 5: the verification layer's build side (design 7.1, 7.7, 8 and fidelity check F6).

The reader takes one verification input, the bundle (``psgs.reader_bundle/1``, written by psgs
``check report`` as ``reader.json``). This module

1. locates every item's anchor in the converted document itself (design 7.1): a ``box`` by its
   id, a ``label`` by the labeled display, line, figure, table or heading, and a ``quote`` by
   searching the source with whitespace normalized, after the same clean-up psgs applies
   (comments, notes and ``\\remove`` blanked, ``\\add`` unwrapped), choosing the occurrence
   nearest to ``near`` when the fragment occurs more than once. The plan's stored offsets are
   never used, so a bundle compiled against a slightly older document still places every item
   whose anchor survives;
2. groups items that share a place (one marker and one card for all of them);
3. marks the two ends of every quoted stretch for the emitter (empty ``<span class="vq">``,
   page contract 5.6);
4. runs F6: with a bundle whose document digest equals this document's, every item is located,
   in the section the plan recorded and in the plan's document order;
5. writes the interface's data files: ``data/verification.js`` (the index: one entry per item
   and per place, small) and ``data/items/<slug>.js`` (an item's records and expected checks,
   loaded when its card is first opened).

Nothing here interprets the records: the summary state of an item (``rollup``) is psgs's, and
the reader only draws it (design 1.2, principle 7). Counts made here (scenarios per verdict) only
feed the one-line hover text.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .tex.ir import Node, plain_text
from .tex.lexer import lex
from .tex.parser import text_of

SCHEMA = "psgs.reader_bundle/1"
INDEX_SCHEMA = "psgw.reader_verification/1"

# The notes the translation never reads inside (psgs texdoc NOTE_COMMANDS).
NOTE_COMMANDS = ("toagent", "toself", "todo", "question")

# Leaves of the tree that the page draws and that a quoted stretch can start or end at.
LEAF_TYPES = {"text", "math", "ref", "cite", "display"}


class BundleError(Exception):
    pass


def load_bundle(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise BundleError(f"cannot read the bundle {path}: {e}") from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise BundleError(f"{path} is not a {SCHEMA} bundle (schema {data.get('schema')!r})"
                          if isinstance(data, dict) else f"{path} is not a JSON object")
    for k in ("document", "run", "items", "scenarios"):
        if k not in data:
            raise BundleError(f"{path}: the bundle has no {k!r}")
    return data


# ---------------------------------------------------------------------------------------------
# The clean source: what the translation reads (psgs checks/core/texdoc.py)
# ---------------------------------------------------------------------------------------------

def _blank(chars: list[str], a: int, b: int) -> None:
    for k in range(a, b):
        if chars[k] != "\n":
            chars[k] = " "


def _group_end(text: str, i: int) -> int:
    """The index after the brace group whose ``{`` is at ``text[i]``."""
    depth, j = 0, i
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise BundleError(f"unbalanced braces from offset {i}")


def clean_source(src: str) -> str:
    """The source with comments, notes and removals blanked and additions unwrapped. It has the
    length of the source, so every offset is an offset into either."""
    chars = list(src)
    i, n = 0, len(src)
    while i < n:                        # comments
        c = src[i]
        if c == "\\":
            i += 2
            continue
        if c == "%":
            j = src.find("\n", i)
            j = n if j < 0 else j
            _blank(chars, i, j)
            i = j
            continue
        i += 1
    text = "".join(chars)
    chars = list(text)
    pat = re.compile(r"\\(?:" + "|".join(NOTE_COMMANDS) + r")(?![A-Za-z])\s*\{")
    for m in pat.finditer(text):        # notes
        try:
            _blank(chars, m.start(), _group_end(text, m.end() - 1))
        except BundleError:
            continue
    text = "".join(chars)
    chars = list(text)
    pat = re.compile(r"\\(remove|add)(?![A-Za-z])\s*\{|\\begin\{removed\}")
    pos = 0
    while True:                         # tracked changes
        m = pat.search(text, pos)
        if m is None:
            break
        if m.group(0).startswith("\\begin"):
            depth, j = 1, len(text)
            for e in re.finditer(r"\\(begin|end)\{removed\}", text[m.end():]):
                depth += 1 if e.group(1) == "begin" else -1
                if depth == 0:
                    j = m.end() + e.end()
                    break
            _blank(chars, m.start(), j)
            pos = j
            continue
        try:
            end = _group_end(text, m.end() - 1)
        except BundleError:
            pos = m.end()
            continue
        if m.group(1) == "remove":
            _blank(chars, m.start(), end)
            pos = end
        else:
            _blank(chars, m.start(), m.end())
            _blank(chars, end - 1, end)
            pos = m.end()
    return "".join(chars)


class QuoteFinder:
    """Whitespace-normalized search of the clean source, with offsets back into the source."""

    def __init__(self, src: str):
        clean = clean_source(src)
        chars: list[str] = []
        where: list[int] = []
        prev_space = True
        for i, c in enumerate(clean):
            if c.isspace():
                if not prev_space:
                    chars.append(" ")
                    where.append(i)
                prev_space = True
            else:
                chars.append(c)
                where.append(i)
                prev_space = False
        self.norm = "".join(chars)
        self.where = where

    def find(self, fragment: str) -> list[tuple[int, int]]:
        frag = " ".join(fragment.split())
        if not frag:
            return []
        out, i = [], self.norm.find(frag)
        while i >= 0:
            out.append((self.where[i], self.where[i + len(frag) - 1] + 1))
            i = self.norm.find(frag, i + 1)
        return out


# ---------------------------------------------------------------------------------------------
# Locating anchors
# ---------------------------------------------------------------------------------------------

@dataclass
class Place:
    """Where one or more items sit: an element of the page (by id) or a quoted stretch."""

    pid: str
    pos: int                              # source offset, for ordering
    target: str | None = None             # element id (box, display, line, float, section)
    quote: tuple[int, int] | None = None  # source range of a quoted stretch
    edge: str | None = None               # "end" for the end of a section
    items: list[str] = field(default_factory=list)
    section: dict[str, Any] | None = None


@dataclass
class Located:
    place: Place | None
    reason: str | None = None             # why it could not be placed


class Locator:
    def __init__(self, src: str, root: Node, labels: dict[str, dict[str, Any]],
                 boxes: dict[str, Node]):
        self.src = src
        self.root = root
        self.labels = labels
        self.boxes = boxes
        self.quotes = QuoteFinder(src)
        self.places: dict[Any, Place] = {}
        # Sections by source range, for "which section is this in".
        self.sections: list[Node] = [n for n in root.walk() if n.type == "section" and n.src]
        # The ids the emitter gives sections (emit.Emitter.b_section): the label, else
        # sec-<number>, else par-<k> counting unlabeled unnumbered headings in document order.
        self.section_ids: dict[int, str] = {}
        k = 0
        for n in root.walk():
            if n.type != "section":
                continue
            if n.get("label"):
                self.section_ids[n.nid] = n["label"]
            elif n.get("number") is not None:
                self.section_ids[n.nid] = f"sec-{n['number']}"
            else:
                k += 1
                self.section_ids[n.nid] = f"par-{k}"
        self.heading_by_title: dict[str, list[Node]] = {}
        for s in self.sections:
            self.heading_by_title.setdefault(_norm_title(plain_text(s["title"])), []).append(s)

    # -- places -----------------------------------------------------------------------------

    def _place(self, key: Any, pos: int, **kw: Any) -> Place:
        p = self.places.get(key)
        if p is None:
            p = Place(pid="", pos=pos, **kw)
            p.section = self.section_at(pos)
            self.places[key] = p
        return p

    def section_at(self, pos: int) -> dict[str, Any] | None:
        """The deepest section whose range contains ``pos``: its id, number and title."""
        best = None
        for s in self.sections:
            if s.src[0] <= pos < s.src[1] and (best is None or s["level"] >= best["level"]):
                best = s
        if best is None:
            return None
        return {"number": best.get("number"), "title": plain_text(best["title"]).strip(),
                "id": self.section_ids[best.nid]}

    def locate(self, anchor: dict[str, Any] | None) -> Located:
        if not isinstance(anchor, dict):
            return Located(None, "no anchor")
        kind, value, near = anchor.get("kind"), anchor.get("value"), anchor.get("near")
        if kind == "box":
            node = self.boxes.get(value)
            if node is None or not node.src:
                return Located(None, f"no box with id {value!r}")
            eid = f"{node['kind']}.{node['id']}"
            return Located(self._place(("el", eid), node.src[0], target=eid))
        if kind == "label":
            return self._locate_label(value)
        if kind == "quote":
            spans = self.quotes.find(value or "")
            if not spans:
                return Located(None, "the quoted text does not occur")
            if len(spans) > 1:
                if not near:
                    return Located(None, f"the quoted text occurs {len(spans)} times")
                ref = self.label_pos(near)
                if ref is None:
                    return Located(None, f"near: no label {near!r}")
                dist = sorted((abs(a - ref), a, b) for a, b in spans)
                if dist[0][0] == dist[1][0]:
                    return Located(None, f"two occurrences are equally near {near!r}")
                span = (dist[0][1], dist[0][2])
            else:
                span = spans[0]
            return Located(self._place(("q",) + span, span[0], quote=span))
        if kind in ("section", "section_end"):
            hits = self._find_section(value)
            if len(hits) != 1:
                return Located(None, f"{len(hits)} sections match {value!r}")
            s = hits[0]
            sid = self.section_ids[s.nid]
            if kind == "section":
                return Located(self._place(("el", sid), s.src[0], target=sid))
            return Located(self._place(("end", sid), s.src[1], target=sid, edge="end"))
        return Located(None, f"unknown anchor kind {kind!r}")

    def label_pos(self, name: str) -> int | None:
        lab = self.labels.get(name)
        node = lab and lab["node"]
        return node.src[0] if node is not None and node.src else None

    def _locate_label(self, name: str) -> Located:
        lab = self.labels.get(name)
        if lab is None:
            return Located(None, f"no \\label{{{name}}}")
        node = lab["node"]
        if node is None or not node.src:
            return Located(None, f"\\label{{{name}}} has no place in the source")
        eid = self.section_ids[node.nid] if node.type == "section" else name
        return Located(self._place(("el", eid), node.src[0], target=eid))

    def _find_section(self, value: str) -> list[Node]:
        by_label = [s for s in self.sections if s.get("label") == value
                    or value in (s.get("labels") or [])]
        return by_label or self.heading_by_title.get(_norm_title(value), [])


def _norm_title(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z]+", " ", s).strip().lower()


# ---------------------------------------------------------------------------------------------
# Marking the ends of quoted stretches for the emitter
# ---------------------------------------------------------------------------------------------

def _text_offsets(src: str, node: Node) -> list[tuple[int, int, int, int]] | None:
    """For a text node: ``(token start, token end, output offset, output length)`` for each
    source token it covers, or None when its text cannot be matched token by token. As in the
    parser, a comment and the end of line after it give nothing."""
    a, b = node.src
    out = []
    pos = 0
    prev = None
    for t in lex(src, a, b):
        if t.kind == "text":
            s = text_of(t.value)
        elif t.kind == "space":
            s = "" if prev == "comment" else " "
        elif t.kind == "tilde":
            s = "\u00a0"
        elif t.kind in ("lbrack", "rbrack"):
            s = t.value
        elif t.kind == "comment":
            s = ""
        else:
            return None
        out.append((t.start, t.end, pos, len(s)))
        pos += len(s)
        prev = t.kind
    if pos != len(node["text"]):
        return None
    return out


def edge_marks(src: str, root: Node, places: list[Place]) -> tuple[dict[int, dict[str, Any]],
                                                                   list[str]]:
    """Where the emitter writes the two ends of each quoted stretch. Returns ``{node id:
    {"before": [html], "after": [html], "at": [(text offset, html)]}}`` and problems."""
    leaves = [n for n in root.walk() if n.type in LEAF_TYPES and n.src and n.src[1] > n.src[0]]
    leaves.sort(key=lambda n: (n.src[0], n.src[1]))
    starts = [n.src[0] for n in leaves]
    marks: dict[int, dict[str, Any]] = {}
    problems: list[str] = []

    def slot(n: Node) -> dict[str, Any]:
        return marks.setdefault(n.nid, {"before": [], "after": [], "at": []})

    def put(edge: str, q: int, html: str) -> bool:
        if edge == "start":
            # The first leaf that ends after q: q is inside it or before it.
            k = next((i for i in range(max(0, bisect.bisect_right(starts, q) - 1), len(leaves))
                      if leaves[i].src[1] > q), None)
            if k is None:
                return False
            n = leaves[k]
            if n.type == "text" and n.src[0] < q:
                offs = _text_offsets(src, n)
                if offs:
                    tok = next(t for t in offs if t[1] > q)
                    if tok[2] > 0:
                        slot(n)["at"].append((tok[2], html))
                        return True
            slot(n)["before"].append(html)
            return True
        # end: the last leaf that starts before q: q - 1 is inside it or after it.
        k = bisect.bisect_left(starts, q) - 1
        if k < 0:
            return False
        n = leaves[k]
        if n.type == "text" and q < n.src[1]:
            offs = _text_offsets(src, n)
            if offs:
                tok = next(t for t in offs if t[1] >= q)
                end = tok[2] + tok[3]
                if end < len(n["text"]):
                    slot(n)["at"].append((end, html))
                    return True
        slot(n)["after"].append(html)
        return True

    for p in places:
        if p.quote is None:
            continue
        items = " ".join(p.items)
        for edge, q in (("start", p.quote[0]), ("end", p.quote[1])):
            html = (f'<span class="vq" data-item="{_attr(items)}" data-place="{p.pid}"'
                    f' data-edge="{edge}"></span>')
            if not put(edge, q, html):
                problems.append(f"{p.pid}: no text to mark the {edge} of the quoted stretch at "
                                f"offset {q}")
    for m in marks.values():
        m["at"].sort(key=lambda x: x[0])
    return marks, problems


def _attr(s: str) -> str:
    return (s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def render_marked(em: Any, n: Node, m: dict[str, Any], inner: Any) -> str:
    """A leaf with the ends of quoted stretches written around it or, for text, inside it.
    ``inner(node)`` renders a node as the emitter would."""
    before = "".join(m["before"])
    after = "".join(m["after"])
    if n.type == "text" and m["at"]:
        text = n["text"]
        terms = n.get("terms") or []          # glossary terms, [start, end, entry id] (T5)
        cuts = []
        for off, html in m["at"]:
            # Never cut through a glossary term: a quoted stretch that starts inside a term
            # starts before it, one that ends inside a term ends after it.
            for a, b, _ in terms:
                if a < off < b:
                    off = a if 'data-edge="start"' in html else b
            cuts.append((off, html))
        cuts.sort(key=lambda x: x[0])
        parts, last = [], 0

        def piece(a: int, b: int) -> str:
            node = Node("text", text=text[a:b])
            sub = [[x - a, y - a, e] for x, y, e in terms if a <= x and y <= b]
            if sub:
                node["terms"] = sub
            return inner(node)

        for off, html in cuts:
            parts.append(piece(last, off))
            parts.append(html)
            last = off
        parts.append(piece(last, len(text)))
        return before + "".join(parts) + after
    body = inner(n)
    if n.type == "display" and body.startswith("<div") and body.endswith("</div>"):
        # Inside the display's block, so that no empty line box is made between blocks.
        head = body.index(">") + 1
        return body[:head] + before + body[head:-6] + after + "</div>"
    return before + body + after


# ---------------------------------------------------------------------------------------------
# The whole stage
# ---------------------------------------------------------------------------------------------

@dataclass
class Stage:
    bundle: dict[str, Any]
    path: Path
    digest_matches: bool
    places: list[Place]
    item_place: dict[str, str]                  # item id -> place id
    unplaced: list[dict[str, Any]]              # items that could not be placed
    scope_unplaced: list[dict[str, Any]]        # scope anchors that could not be placed
    scope_places: dict[str, dict[str, Any]]     # assumption id -> its scope with place ids
    marks: dict[int, dict[str, Any]]
    problems: list[str]
    section_mismatch: list[str]
    order_mismatch: list[str]

    def f6(self, emitted_ids: set[str], html: str) -> tuple[bool, Any]:
        """F6 on the emitted page: every item located, its place present in the page, in the
        section and order the plan recorded."""
        missing = []
        for p in self.places:
            if not p.items:
                continue
            if p.target is not None and p.target not in emitted_ids:
                missing.append(f"{p.pid} ({', '.join(p.items)}): no element #{p.target} in the page")
            if p.quote is not None:
                for edge in ("start", "end"):
                    if f'data-place="{p.pid}" data-edge="{edge}"' not in html:
                        missing.append(f"{p.pid} ({', '.join(p.items)}): the {edge} of the quoted "
                                       f"stretch is not in the page")
        fails = ([f"{u['id']}: not placed ({u['reason']})" for u in self.unplaced] + missing
                 + self.section_mismatch + self.order_mismatch + self.problems)
        n = sum(len(p.items) for p in self.places)
        return (not fails), (fails or f"{n} items placed at {sum(1 for p in self.places if p.items)}"
                             f" places, in the sections and order the plan recorded")


def stage(bundle_path: Path, src: str, root: Node, labels: dict[str, dict[str, Any]],
          boxes: dict[str, Node]) -> Stage:
    bundle = load_bundle(bundle_path)
    digest = hashlib.sha256(src.encode("utf-8")).hexdigest()
    loc = Locator(src, root, labels, boxes)
    item_loc: dict[str, Place] = {}
    unplaced = []
    for it in bundle["items"]:
        got = loc.locate(it.get("anchor"))
        if got.place is None:
            unplaced.append({"id": it["id"], "anchor": it.get("anchor"), "reason": got.reason})
        else:
            got.place.items.append(it["id"])
            item_loc[it["id"]] = got.place
    # Scope anchors of assumptions (where an assumption is revoked, partly revoked, replaced or
    # ends with a section): places too, without markers of their own.
    scope_places: dict[str, dict[str, Any]] = {}
    scope_unplaced = []
    scope_anchor_places: list[tuple[dict, str, Place | None]] = []
    for it in bundle["items"]:
        sc = it.get("scope")
        if not isinstance(sc, dict):
            continue
        for anchor, where in _scope_anchors(sc):
            got = loc.locate(anchor)
            scope_anchor_places.append((anchor, where, got.place))
            if got.place is None:
                scope_unplaced.append({"id": it["id"], "where": where, "anchor": anchor,
                                       "reason": got.reason})
    # Number the places in document order.
    places = sorted(loc.places.values(), key=lambda p: (p.pos, p.quote or (0, 0)))
    for k, p in enumerate(places, 1):
        p.pid = f"p{k}"
    for it in bundle["items"]:
        sc = it.get("scope")
        if isinstance(sc, dict):
            scope_places[it["id"]] = _scope_with_places(sc, loc)
    marks, problems = edge_marks(src, root, places)

    # F6: sections and order.
    section_mismatch = []
    for it in bundle["items"]:
        p = item_loc.get(it["id"])
        if p is None or not it.get("section"):
            continue
        if not _same_section(it["section"], p.section):
            have = p.section and (p.section["number"] or p.section["title"])
            section_mismatch.append(f"{it['id']}: placed in section {have!r}, the plan says "
                                    f"{it['section']!r}")
    order_mismatch = []
    placed = [(it.get("order", 0), item_loc[it["id"]].pos, it["id"]) for it in bundle["items"]
              if it["id"] in item_loc]
    placed.sort()
    for (o1, p1, i1), (o2, p2, i2) in zip(placed, placed[1:]):
        if p2 < p1:
            order_mismatch.append(f"{i2} (order {o2}) is placed before {i1} (order {o1})")
    return Stage(bundle=bundle, path=Path(bundle_path),
                 digest_matches=(bundle["document"].get("digest") == digest),
                 places=places, item_place={i: p.pid for i, p in item_loc.items()},
                 unplaced=unplaced, scope_unplaced=scope_unplaced, scope_places=scope_places,
                 marks=marks, problems=problems, section_mismatch=section_mismatch,
                 order_mismatch=order_mismatch)


def _scope_anchors(sc: dict[str, Any]):
    ends = sc.get("ends") or {}
    if isinstance(ends.get("at"), dict):
        yield ends["at"], "ends"
    for k, pe in enumerate(sc.get("partial_ends") or []):
        if isinstance(pe, dict) and isinstance(pe.get("at"), dict):
            yield pe["at"], f"partial_ends[{k}]"
    for k, ce in enumerate(sc.get("conditional_ends") or []):
        e = (ce or {}).get("ends") or {}
        if isinstance(e.get("at"), dict):
            yield e["at"], f"conditional_ends[{k}]"


def _scope_with_places(sc: dict[str, Any], loc: Locator) -> dict[str, Any]:
    def pid(anchor: Any) -> str | None:
        if not isinstance(anchor, dict):
            return None
        got = loc.locate(anchor)
        return got.place.pid if got.place else None

    ends = dict(sc.get("ends") or {})
    ends["place"] = pid(ends.get("at"))
    partial = [dict(pe, place=pid(pe.get("at"))) for pe in sc.get("partial_ends") or []
               if isinstance(pe, dict)]
    cond = []
    for ce in sc.get("conditional_ends") or []:
        if isinstance(ce, dict):
            e = dict(ce.get("ends") or {})
            e["place"] = pid(e.get("at"))
            cond.append({"ends": e, "when": ce.get("when")})
    return {"start": pid(sc.get("start")), "ends": ends, "partial_ends": partial,
            "conditional_ends": cond}


def _same_section(recorded: str, sec: dict[str, Any] | None) -> bool:
    """By number (the bundle's section is "number title"); a \\paragraph heading has no number,
    and the plan records its title alone, so that is compared instead."""
    if sec is None:
        return False
    num = sec.get("number")
    if num is not None:
        return recorded.split(" ", 1)[0] == str(num)
    return _norm_title(recorded) == _norm_title(sec.get("title") or "")


# ---------------------------------------------------------------------------------------------
# Data files for the interface
# ---------------------------------------------------------------------------------------------

# Index fields copied from each item as they are (the plan's and psgs's own words and values).
ITEM_FIELDS = ("kind", "label", "status", "reason", "note", "provisional", "section",
               "assumption_kind", "claim_kind", "relation", "methods", "rests_on",
               "justifies", "expect", "excluded")
ROLLUP_FIELDS = ("state", "preview_state", "evidence", "counts", "flags", "stale", "by_scenario",
                 "checks", "design_only")
# Fields an item's own data file holds (loaded when its card is first opened).
DETAIL_FIELDS = ("records", "expected", "structural", "in_force", "tolerance", "measured_as", "for",
                 "options", "scenarios", "digest", "statement")


def file_name(slug: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", slug)


def _hover_counts(it: dict[str, Any]) -> dict[str, Any]:
    """What the one-line hover text of 7.2 needs beyond the rollup: for an assumption, how many
    scenarios hold and are violated (as intended or not); for a claim, whether a record says how
    many replicates would resolve it."""
    r = it.get("rollup") or {}
    out: dict[str, Any] = {}
    if it.get("kind") == "assumption":
        expect = it.get("expect") or {}
        c = {"holds": 0, "violated_expected": 0, "violated": 0, "inconclusive": 0}
        for sc, v in (r.get("by_scenario") or {}).items():
            if v in ("holds", "by_construction"):
                c["holds"] += 1
            elif v == "violated":
                c["violated_expected" if expect.get(sc) == "violated" else "violated"] += 1
            elif v == "inconclusive":
                c["inconclusive"] += 1
        out["scenarios"] = c
    out["needs_replicates"] = any(rec.get("verdict") == "inconclusive"
                                  and rec.get("replicates_needed")
                                  for rec in it.get("records") or [])
    return out


def index_data(st: Stage, report_href: str | None) -> dict[str, Any]:
    """The index the interface loads with the page (data/verification.js)."""
    b = st.bundle
    attention: dict[str, list[str]] = {}
    for name, rows in (b.get("attention") or {}).items():
        for row in rows or []:
            if isinstance(row, dict) and row.get("id"):
                attention.setdefault(row["id"], [])
                if name not in attention[row["id"]]:
                    attention[row["id"]].append(name)
    needed_by: dict[str, list[str]] = {}
    for it in b["items"]:
        for a in it.get("rests_on") or []:
            needed_by.setdefault(a, []).append(it["id"])
    items: dict[str, Any] = {}
    for it in b["items"]:
        e = {k: it.get(k) for k in ITEM_FIELDS if k in it}
        e["rollup"] = {k: (it.get("rollup") or {}).get(k) for k in ROLLUP_FIELDS}
        e["place"] = st.item_place.get(it["id"])
        e["file"] = "items/" + file_name(it.get("slug") or it["id"])
        e["slug"] = it.get("slug")
        e["hover"] = _hover_counts(it)
        e["attention"] = attention.get(it["id"], [])
        if it.get("kind") == "assumption":
            e["needed_by"] = needed_by.get(it.get("label"), [])
            e["scope"] = st.scope_places.get(it["id"])
        e["n_records"] = len(it.get("records") or [])
        e["methods_expected"] = sorted({x.get("method") for x in it.get("expected") or []
                                        if x.get("method")})
        items[it["id"]] = e
    places = []
    for p in st.places:
        places.append({"id": p.pid, "target": p.target, "quote": p.quote is not None,
                       "edge": p.edge, "items": p.items,
                       "section": p.section and {"number": p.section["number"],
                                                 "title": p.section["title"]}})
    run = b.get("run") or {}
    doc = b.get("document") or {}
    return {
        "schema": INDEX_SCHEMA,
        "bundle": b.get("schema"),
        "run": {k: run.get(k) for k in ("profiles", "evidential", "tools", "plan_digest",
                                         "records", "expected_from", "replicates")},
        "document": {"commit": doc.get("commit"), "digest": doc.get("digest"),
                     "matches": st.digest_matches},
        "tolerance": b.get("tolerance"),
        "report": report_href,
        "scenarios": {k: {"kind": v.get("kind"), "title": v.get("title"),
                          "description": v.get("description"),
                          "sizes": v.get("sizes"), "diagram": bool(v.get("diagram"))}
                      for k, v in (b.get("scenarios") or {}).items()},
        "order": [it["id"] for it in b["items"]],
        "items": items,
        "places": places,
        "unplaced": [u["id"] for u in st.unplaced],
        "summary": b.get("summary"),
    }


def item_data(it: dict[str, Any]) -> dict[str, Any]:
    return {"id": it["id"], **{k: it.get(k) for k in DETAIL_FIELDS if k in it}}


def _js(name: str, value: Any) -> str:
    # JSON is JavaScript; "</" is escaped so that the data can never close a script element.
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"reader.register({json.dumps(name)}, {body});\n"


def write_data(out: Path, st: Stage) -> dict[str, Any]:
    """Write data/verification.js and data/items/*.js. Returns counts for build.json."""
    data = out / "data"
    items_dir = data / "items"
    if items_dir.exists():
        for f in items_dir.glob("*.js"):
            f.unlink()
    items_dir.mkdir(parents=True, exist_ok=True)
    # The full report beside the bundle (one self-contained page) is copied into the site, so
    # that its links work when the folder is served, moved or packed.
    report = st.path.parent / "index.html"
    report_href = None
    copied = out / "report" / "index.html"
    if report.exists():
        copied.parent.mkdir(exist_ok=True)
        shutil.copyfile(report, copied)
        report_href = "report/index.html"
    elif copied.exists():
        copied.unlink()
    index = index_data(st, report_href)
    (data / "verification.js").write_text(_js("verification", index))
    seen: set[str] = set()
    for it in st.bundle["items"]:
        name = index["items"][it["id"]]["file"]
        if name in seen:
            raise BundleError(f"two items share the data file {name}")
        seen.add(name)
        (data / (name + ".js")).write_text(_js(name, item_data(it)))
    states: dict[str, int] = {}
    for it in st.bundle["items"]:
        s = (it.get("rollup") or {}).get("state")
        states[s] = states.get(s, 0) + 1
    return {"items": len(st.bundle["items"]), "places": len(st.places),
            "places_with_markers": sum(1 for p in st.places if p.items), "states": states}


def run_f6(res: Any, bundle_path: Path, src: str, conv: Any, st: Any, math_html: dict[int, str],
           cites: dict[str, Any]) -> Stage:
    """Stage 5 inside the build: locate, emit the article once to see that every place made it
    into the page, and record F6 (``res`` is build.Result). With a bundle of another version of
    the document F6 is not run; what could not be placed is listed as warnings."""
    from .emit import Emitter
    vs = stage(bundle_path, src, conv.root, st.labels, st.boxes)
    em = Emitter(math_html, cites)
    em.marks = vs.marks
    html = em.blocks(conv.root.children)
    ok, detail = vs.f6(em.ids, html)
    doc = vs.bundle.get("document") or {}
    info = {"bundle": str(bundle_path), "bundle_commit": doc.get("commit"),
            "digest_matches": vs.digest_matches,
            "unplaced": vs.unplaced, "scope_unplaced": vs.scope_unplaced}
    if vs.digest_matches:
        res.set("F6", ok, detail, **info)
    else:
        res.set("F6", None, f"the bundle describes another version of the document (commit "
                            f"{doc.get('commit')}); items are placed by anchor, "
                            f"{len(vs.unplaced)} could not be", **info)
        res.warnings.extend(f"verification: {u['id']} not placed ({u['reason']})"
                            for u in vs.unplaced)
    res.warnings.extend(f"verification: scope of {u['id']} ({u['where']}) not placed "
                        f"({u['reason']})" for u in vs.scope_unplaced)
    return vs
