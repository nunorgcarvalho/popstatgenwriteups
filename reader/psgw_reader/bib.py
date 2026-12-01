"""Citations and the reference list (reader_design.md, section 4.7).

The reference list is read from the ``.bbl`` that stage 1 (pdflatex + bibtex) produces, so it has
the same entries, in the same order and with the same numbers as the PDF. This module

* parses the ``.bbl`` into :class:`BibEntry` objects (key, number, the natbib author and year
  labels, and the entry as HTML),
* checks the numbers against the ``\\bibcite`` lines of the ``.aux`` (the PDF's own record),
* resolves a citation command the way natbib does with ``numbers,sort&compress`` (the options
  ``config.sty`` loads) into a list of tokens, so the emitter can link each number, and
* emits markup obeying the page contract (design 5.6): ``<a class="ref" data-ref-type="cite">`` for
  a citation and ``<ol class="bibliography">`` of ``<li id="cite:<key>">`` for the list.

It does not interpret the bibliography style: whatever ``bibtex`` wrote into the ``.bbl`` is the
entry. The ``.bbl`` TeX (``\\newblock``, ``\\emph``, accents, ``\\doi``, ``\\url``) is turned into
HTML by a small table; a command outside the table raises :class:`BibError` naming the entry,
following the converter's rule that nothing unknown is silently dropped (F2).
"""

from __future__ import annotations

import dataclasses
import html
import re
from pathlib import Path
from typing import Sequence

from ._texscan import TexScanError, match_brace, read_group, read_optional


class BibError(ValueError):
    """The .bbl or a citation could not be understood, or a key does not resolve (F4)."""


@dataclasses.dataclass(frozen=True)
class BibEntry:
    key: str
    number: int  # 1-based, the order of the .bbl (as printed in the PDF)
    short: str  # natbib's short author label, e.g. 'Sunde et al.'
    year: str  # e.g. '2024' or '1921a'
    long: str  # natbib's full author list
    html: str  # the entry's text as HTML, without the list item wrapper
    text: str  # the entry's text with markup removed (for search and tests)

    @property
    def anchor(self) -> str:
        return f"cite:{self.key}"


# --------------------------------------------------------------------------------------
# TeX in .bbl entries to HTML
# --------------------------------------------------------------------------------------

_ACCENTS = {
    # accent command -> {letter: character}
    "'": {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú", "y": "ý", "A": "Á", "E": "É", "I": "Í", "O": "Ó", "U": "Ú", "c": "ć", "n": "ń", "s": "ś", "z": "ź"},
    "`": {"a": "à", "e": "è", "i": "ì", "o": "ò", "u": "ù", "A": "À", "E": "È", "I": "Ì", "O": "Ò", "U": "Ù"},
    '"': {"a": "ä", "e": "ë", "i": "ï", "o": "ö", "u": "ü", "A": "Ä", "E": "Ë", "I": "Ï", "O": "Ö", "U": "Ü", "y": "ÿ"},
    "^": {"a": "â", "e": "ê", "i": "î", "o": "ô", "u": "û", "A": "Â", "E": "Ê", "I": "Î", "O": "Ô", "U": "Û"},
    "~": {"a": "ã", "n": "ñ", "o": "õ", "A": "Ã", "N": "Ñ", "O": "Õ"},
    "c": {"c": "ç", "C": "Ç", "s": "ş", "S": "Ş"},
    "v": {"c": "č", "s": "š", "z": "ž", "r": "ř", "e": "ě", "n": "ň", "C": "Č", "S": "Š", "Z": "Ž", "R": "Ř", "E": "Ě", "N": "Ň"},
    "u": {"a": "ă", "g": "ğ", "A": "Ă", "G": "Ğ"},
    "=": {"a": "ā", "e": "ē", "i": "ī", "o": "ō", "u": "ū"},
    ".": {"z": "ż", "Z": "Ż"},
    "H": {"o": "ő", "u": "ű", "O": "Ő", "U": "Ű"},
}

_LETTERS = {
    "o": "ø", "O": "Ø", "ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å",
    "l": "ł", "L": "Ł", "i": "ı", "j": "ȷ",
}

_SYMBOLS = {"&": "&", "%": "%", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}", " ": " ", ",": "\u2009", "-": "", "/": "", "@": "", "\\": " "}



def _tex_to_html(s: str, key: str) -> str:
    """Convert the TeX of one bibliography entry (or label) to HTML."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "{":
            j = match_brace(s, i)
            inner = s[i + 1 : j]
            # '{\em text}' and '{\bf text}' scoped declarations; otherwise a case-protecting group.
            m = re.match(r"\s*\\(em|it|bf|sc|tt)\b\s*", inner)
            if m:
                tag = {"em": "em", "it": "em", "bf": "strong", "sc": "span class=\"sc\"", "tt": "code"}[m.group(1)]
                close = tag.split()[0]
                out.append(f"<{tag}>{_tex_to_html(inner[m.end():], key)}</{close}>")
            else:
                out.append(_tex_to_html(inner, key))
            i = j + 1
            continue
        if c == "}":
            raise BibError(f"{key}: unbalanced '}}' in entry")
        if c == "~":
            out.append("\u00a0")
            i += 1
            continue
        if c == "-" and s.startswith("---", i):
            out.append("\u2014")
            i += 3
            continue
        if c == "-" and s.startswith("--", i):
            out.append("\u2013")
            i += 2
            continue
        if c == "`" and s.startswith("``", i):
            out.append("\u201c")
            i += 2
            continue
        if c == "'" and s.startswith("''", i):
            out.append("\u201d")
            i += 2
            continue
        if c == "'":  # TeX's text-mode apostrophe is a right single quote
            out.append("\u2019")
            i += 1
            continue
        if c == "`":
            out.append("\u2018")
            i += 1
            continue
        if c == "%":  # a comment: skip to end of line
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        if c != "\\":
            out.append(html.escape(c, quote=False))
            i += 1
            continue
        # a control sequence
        m = re.match(r"\\([A-Za-z]+)", s[i:])
        if m is None:
            sym = s[i + 1] if i + 1 < n else ""
            if sym in _ACCENTS:
                i, text = _accent(s, i + 2, sym, key)
                out.append(html.escape(text, quote=False))
                continue
            if sym in _SYMBOLS:
                out.append(html.escape(_SYMBOLS[sym], quote=False))
                i += 2
                continue
            raise BibError(f"{key}: unsupported TeX '\\{sym}' in bibliography entry")
        name = m.group(1)
        i += m.end()
        if name in _ACCENTS and name in ("c", "v", "u", "H"):
            i, text = _accent(s, i, name, key)
            out.append(html.escape(text, quote=False))
        elif name in _LETTERS:
            out.append(_LETTERS[name])
            if i < n and s[i] == " ":
                i += 1
        elif name == "newblock":
            out.append('<span class="bib-sep"></span>')
        elif name in ("emph", "textit", "textsl"):
            arg, i = read_group(s, i)
            out.append(f"<em>{_tex_to_html(arg, key)}</em>")
        elif name == "textbf":
            arg, i = read_group(s, i)
            out.append(f"<strong>{_tex_to_html(arg, key)}</strong>")
        elif name in ("texttt", "url"):
            arg, i = read_group(s, i)
            txt = html.escape(_plain(arg), quote=True)
            if name == "url":
                out.append(f'<a class="url" href="{txt}">{txt}</a>')
            else:
                out.append(f"<code>{_tex_to_html(arg, key)}</code>")
        elif name == "doi":
            arg, i = read_group(s, i)
            d = html.escape(_plain(arg), quote=True)
            out.append(f'doi: <a class="doi" href="https://doi.org/{d}">{d}</a>')
        elif name == "natexlab":
            # natbib with numeric citations prints no a/b/c year suffix (the PDF's list has none).
            _, i = read_group(s, i)
        elif name == "penalty":
            m2 = re.match(r"-?\d+", s[i:])
            i += m2.end() if m2 else 0
        elif name in ("relax", "unskip", "allowbreak"):
            pass
        elif name in ("bibinfo", "bibfield"):
            _, i = read_group(s, i)
            arg, i = read_group(s, i)
            out.append(_tex_to_html(arg, key))
        elif name == "providecommand":  # preamble of the .bbl; never inside an entry
            raise BibError(f"{key}: \\providecommand inside an entry")
        else:
            raise BibError(f"{key}: unsupported TeX command '\\{name}' in bibliography entry")
    return "".join(out)


def _accent(s: str, i: int, accent: str, key: str) -> tuple[int, str]:
    """Apply an accent command whose argument starts at ``i``; return (next index, character)."""
    j = i
    while j < len(s) and s[j] == " " and accent.isalpha():
        j += 1
    if j < len(s) and s[j] == "{":
        k = match_brace(s, j)
        arg, nxt = s[j + 1 : k].strip(), k + 1
    elif j < len(s) and s[j] == "\\":
        m = re.match(r"\\([A-Za-z]+)", s[j:])
        if not m:
            raise BibError(f"{key}: accent command with an unsupported argument")
        arg, nxt = m.group(0), j + m.end()
    elif j < len(s):
        arg, nxt = s[j], j + 1
    else:
        raise BibError(f"{key}: accent command with no argument")
    if arg in ("\\i", "i"):
        arg = "i"
    table = _ACCENTS[accent]
    if arg in table:
        return nxt, table[arg]
    raise BibError(f"{key}: accent '\\{accent}' on '{arg}' is not in the converter's table")


def _plain(s: str) -> str:
    """TeX to plain text (no markup): used for URLs and for the ``text`` field."""
    h = _tex_to_html(s, "text")
    h = re.sub(r"<[^>]+>", "", h)
    return html.unescape(h)


# --------------------------------------------------------------------------------------
# Parsing the .bbl
# --------------------------------------------------------------------------------------


def _split_label(label: str, key: str) -> tuple[str, str, str]:
    """natbib's ``Short(year)Long`` label to (short, year, long). The year may hold braces."""
    depth = 0
    start = None
    i = 0
    while i < len(label):
        c = label[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            i = match_brace(label, i) + 1
            continue
        if c == "(" and start is None:
            start = i
        elif c == ")" and start is not None:
            return label[:start], label[start + 1 : i], label[i + 1 :]
        i += 1
    raise BibError(f"{key}: bibitem label has no '(year)': {label!r}")


def parse_bbl(text: str) -> list[BibEntry]:
    """Parse a natbib ``.bbl`` into entries, numbered 1.. in file order."""
    m = re.search(r"\\begin\{thebibliography\}\s*\{[^}]*\}", text)
    if m is None:
        raise BibError("no \\begin{thebibliography} in the .bbl")
    end = text.find("\\end{thebibliography}", m.end())
    if end < 0:
        raise BibError("no \\end{thebibliography} in the .bbl")
    body = text[m.end() : end]
    entries: list[BibEntry] = []
    marks = [mm for mm in re.finditer(r"\\bibitem", body)]
    for idx, mm in enumerate(marks):
        stop = marks[idx + 1].start() if idx + 1 < len(marks) else len(body)
        i = mm.end()
        try:
            label, i = read_optional(body, i)
            key, i = read_group(body, i)
        except TexScanError as e:
            raise BibError(f"malformed \\bibitem near offset {mm.start()}: {e}") from e
        key = key.strip()
        if label is None:
            raise BibError(f"{key}: the .bbl entry has no natbib label; the bibliography style is not natbib-compatible")
        short, year, long_ = _split_label(label, key)
        rest = body[i:stop].strip()
        entries.append(
            BibEntry(
                key=key,
                number=idx + 1,
                short=_plain(short).strip(),
                year=_plain(year).strip(),
                long=_plain(long_).strip(),
                html=_tex_to_html(rest, key),
                text=re.sub(r"\s+", " ", _plain(rest.replace("\\newblock", " "))).strip(),
            )
        )
    keys = [e.key for e in entries]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        raise BibError("duplicate keys in the .bbl: " + ", ".join(sorted(dup)))
    return entries


def read_bbl(path: Path | str) -> list[BibEntry]:
    return parse_bbl(Path(path).read_text(encoding="utf-8"))


_BIBCITE = re.compile(r"\\bibcite\{([^}]*)\}\{\{(\d+)\}\{((?:[^{}]|\{[^{}]*\})*)\}")


def aux_numbers(aux_text: str) -> dict[str, tuple[int, str, str]]:
    """The PDF's own record of each citation: key -> (number, year, short label).

    natbib writes ``\\bibcite{key}{{N}{year}{{short}}{{long}}}`` into the .aux.
    """
    out: dict[str, tuple[int, str, str]] = {}
    for line in aux_text.splitlines():
        m = _BIBCITE.match(line)
        if not m:
            continue
        rest = line[m.end() :]
        sm = re.match(r"\{\{((?:[^{}]|\{[^{}]*\})*)\}\}", rest)
        out[m.group(1)] = (int(m.group(2)), _plain(m.group(3)).strip(), _plain(sm.group(1)).strip() if sm else "")
    return out


def check_against_aux(entries: Sequence[BibEntry], aux_text: str) -> list[str]:
    """Differences between the entries and the .aux's record (number, year, short label), as messages."""
    aux = aux_numbers(aux_text)
    msgs = []
    for e in entries:
        if e.key not in aux:
            msgs.append(f"{e.key}: in the .bbl but not cited in the .aux")
            continue
        n, year, short = aux[e.key]
        if n != e.number:
            msgs.append(f"{e.key}: .bbl number {e.number} but .aux number {n}")
        if e.year != year or e.short != short:
            msgs.append(f"{e.key}: .bbl label {e.short!r} {e.year!r} but .aux label {short!r} {year!r}")
    for k in sorted(set(aux) - {e.key for e in entries}):
        msgs.append(f"{k}: cited in the .aux but missing from the .bbl")
    return msgs


# --------------------------------------------------------------------------------------
# Citation commands
# --------------------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class CiteToken:
    """One piece of a rendered citation. ``keys`` is empty for punctuation and notes."""

    text: str
    keys: tuple[str, ...] = ()


CITE_COMMANDS = ("cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear")


def _compress(numbers: list[int]) -> list[tuple[int, int]]:
    """natbib ``sort&compress``: runs of three or more consecutive numbers become a range."""
    runs: list[tuple[int, int]] = []
    for n in sorted(set(numbers)):
        if runs and n == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], n)
        else:
            runs.append((n, n))
    return runs


class Citations:
    """Resolves citation commands against a bibliography."""

    def __init__(self, entries: Sequence[BibEntry]):
        self.entries = list(entries)
        self.by_key = {e.key: e for e in entries}

    def entry(self, key: str) -> BibEntry:
        try:
            return self.by_key[key]
        except KeyError:
            raise BibError(f"citation key {key!r} is not in the bibliography") from None

    def cite(self, command: str, keys: Sequence[str], pre: str | None = None, post: str | None = None, star: bool = False) -> list[CiteToken]:
        """Tokens for ``\\<command>[pre][post]{keys}`` with natbib's ``numbers,sort&compress``.

        ``\\citep{a,b}`` gives ``[1, 2]`` (ranges of three or more compress: ``[1-3]``);
        ``\\citet{a}`` gives ``Short et al. [1]``; ``\\citealp`` and ``\\citealt`` are the same
        without brackets. ``pre`` and ``post`` are the optional notes (plain text).
        """
        if command not in CITE_COMMANDS:
            raise BibError(f"unsupported citation command \\{command} (supported: {', '.join(CITE_COMMANDS)})")
        keys = [k.strip() for k in keys if k.strip()]
        if not keys:
            raise BibError(f"\\{command} with no keys")
        ents = [self.entry(k) for k in keys]
        toks: list[CiteToken] = []

        def numbers_part(es: Sequence[BibEntry]) -> list[CiteToken]:
            out: list[CiteToken] = []
            by_num = {e.number: e for e in es}
            for ri, (a, b) in enumerate(_compress(list(by_num))):
                if ri:
                    out.append(CiteToken(", "))
                if b - a >= 2:
                    out.append(CiteToken(f"{a}\u2013{b}", tuple(by_num[x].key for x in range(a, b + 1) if x in by_num)))
                else:
                    for x in range(a, b + 1):
                        if x > a:
                            out.append(CiteToken(", "))
                        out.append(CiteToken(str(x), (by_num[x].key,)))
            return out

        bracket = command in ("cite", "citep", "citet")
        if command in ("citep", "citealp", "cite", "citealt") :
            inner = numbers_part(ents)
            if pre:
                toks.append(CiteToken(pre + " "))
            toks += inner
            if post:
                toks.append(CiteToken(", " + post))
            if command in ("citep", "cite"):
                toks = [CiteToken("[")] + toks + [CiteToken("]")]
        elif command == "citet":
            for i, e in enumerate(ents):
                if i:
                    toks.append(CiteToken(", "))
                who = e.long if star and e.long else e.short
                toks += [CiteToken(who + " ["), CiteToken(str(e.number), (e.key,)), CiteToken("]")]
            if post:
                toks.append(CiteToken(" " + post))
        elif command == "citeauthor":
            for i, e in enumerate(ents):
                if i:
                    toks.append(CiteToken(", "))
                toks.append(CiteToken(e.long if star and e.long else e.short, (e.key,)))
        elif command == "citeyear":
            for i, e in enumerate(ents):
                if i:
                    toks.append(CiteToken(", "))
                toks.append(CiteToken(e.year, (e.key,)))
        return toks


def cite_node(cites: "Citations", node) -> list[CiteToken]:
    """Tokens for the converter's ``cite`` node (design 4.3): ``cmd``, ``keys``, and ``options``.

    ``node`` is the ``Node.to_json()`` dict or the ``Node``. A single optional argument is natbib's
    post note; the converter's ``pre`` (when it records both) is read from ``pre`` / ``post`` keys.
    An unresolved key raises :class:`BibError` (check F4).
    """
    get = node.get
    cmd = get("cmd")
    star = cmd.endswith("*") if cmd else False
    post = get("post") if get("post") is not None else get("options")
    return cites.cite((cmd or "").rstrip("*"), list(get("keys") or []), get("pre"), post, star)


def citation_text(tokens: Sequence[CiteToken]) -> str:
    return "".join(t.text for t in tokens)


def citation_html(tokens: Sequence[CiteToken]) -> str:
    """Markup for a citation: each keyed token is ``<a class="ref" data-ref-type="cite">``.

    A token for a range (``3-5``) links to its first key and lists all of them in ``data-keys``.
    """
    out = []
    for t in tokens:
        if t.keys:
            k = t.keys[0]
            extra = f' data-keys="{html.escape(" ".join(t.keys), quote=True)}"' if len(t.keys) > 1 else ""
            out.append(
                f'<a class="ref" href="#cite:{html.escape(k, quote=True)}" data-ref="cite:{html.escape(k, quote=True)}" data-ref-type="cite"{extra}>{html.escape(t.text, quote=False)}</a>'
            )
        else:
            out.append(html.escape(t.text, quote=False))
    return "".join(out)


def bibliography_html(entries: Sequence[BibEntry]) -> str:
    """The reference list: ``<ol class="bibliography">`` with one ``<li id="cite:<key>">`` per entry."""
    items = [f'<li id="{e.anchor}" data-number="{e.number}">{e.html}</li>' for e in entries]
    return '<ol class="bibliography">\n' + "\n".join(items) + "\n</ol>"


# --------------------------------------------------------------------------------------
# Reading a citation command out of source text
# --------------------------------------------------------------------------------------

_CITE_CMD = re.compile(r"\\(" + "|".join(sorted(CITE_COMMANDS, key=len, reverse=True)) + r")(?![A-Za-z])(\*?)")


def parse_cite_command(text: str, i: int) -> tuple[str, bool, str | None, str | None, list[str], int]:
    """Parse a citation command starting at ``text[i]`` (a backslash).

    Returns ``(command, star, pre, post, keys, end)``. A single optional argument is the POST
    note, two are (pre, post), as in natbib.
    """
    m = _CITE_CMD.match(text, i)
    if m is None:
        raise BibError(f"not a supported citation command at offset {i}: {text[i:i+20]!r}")
    j = m.end()
    opt1, j = read_optional(text, j)
    opt2, j = read_optional(text, j)
    keys_s, j = read_group(text, j)
    pre, post = (opt1, opt2) if opt2 is not None else (None, opt1)
    return m.group(1), bool(m.group(2)), pre, post, [k.strip() for k in keys_s.split(",")], j
