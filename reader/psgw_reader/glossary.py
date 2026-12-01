"""The glossary layer (design section 6): glossary.yaml loaded and checked, symbols in formulas
matched to entries and wrapped, terms in prose marked, the glossary data file for the cards,
and the appendix tables rendered from the YAML.

Symbols (6.2). Every formula is read as a sequence of atoms: a base (a letter, a Greek letter, a
font or accent group, or a document macro that stands for one) with its subscripts and
superscripts, and a parenthesized argument list where some entry is written in function notation
(``m(i)``, ``\\Mu(i,j)``). Each atom is compared, whole, with the templates of the glossary
(every entry's ``symbol`` and ``forms``). In a template the index letters of the YAML's
``placeholders`` table stand for any index of their type, including the ``literals`` of that
type and, for individuals, a parent written as ``m(i)``; a generation also matches ``t+1`` and
a number. The most specific template wins (literal parts count more than placeholders, a
repeated placeholder adds a constraint, an argument list adds one). When two entries match
equally, the atom is left alone and reported: the reader never guesses. A matched atom, scripts
included, becomes ``{\\mathord{\\htmlData{gloss=<id>}{...}}}``. The ``\\mathord`` keeps the atom an
ordinary symbol as a whole, so the spacing KaTeX puts around it stays outside the glossary span
(a bare ``\\htmlData`` span would hold the space after the symbol, and the pointer target with
it); check F7 measures that the layout does not change. Operators and relations are never
wrapped.

Terms (6.3). An entry whose ``introduced_as`` is ``bold`` (``emphasis``) has its home at the
first bold (italic) span of the document whose text is the term or an alias. Later occurrences
in running text are matched by term and aliases, ignoring case, allowing a plural ending, and
treating hyphens and spaces alike. Matches are recorded on the tree's text nodes as attributes
(``terms``, ``gloss_home``); the tree's structure is not changed.

Entries of the ``convention`` kind describe notation rules by example (a hat, a bold face, a
superscript); their symbols are not matched in formulas and their terms not in prose, and the
report says so.
"""

from __future__ import annotations

import collections
import html as htmlmod
import importlib.util
import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterator

import yaml

from .tex.ir import Node, plain_text

SCHEMA = "psgw.reader_glossary/1"
EXCLUDED_KINDS = ("convention",)

# -- loading ----------------------------------------------------------------------------------


class GlossaryError(Exception):
    pass


@dataclass
class Glossary:
    path: Path
    data: dict[str, Any]
    entries: list[dict[str, Any]]
    by_id: dict[str, dict[str, Any]]
    placeholders: dict[str, str]           # letter -> type
    literals: dict[str, list[str]]         # type -> letters
    errors: list[str] = field(default_factory=list)

    def letters_of(self, kind: str) -> set[str]:
        return {k for k, v in self.placeholders.items() if v == kind} | \
            set(self.literals.get(kind, []))

    @property
    def index_letters(self) -> set[str]:
        out = set(self.placeholders)
        for v in self.literals.values():
            out.update(v)
        return out


def find_glossary(doc: Path) -> Path | None:
    p = doc.parent / "glossary.yaml"
    return p if p.is_file() else None


def _make_glossary_module(path: Path):
    """scripts/make_glossary.py of the repository the glossary lives in, if there is one."""
    for parent in path.resolve().parents:
        cand = parent / "scripts" / "make_glossary.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("_psgw_make_glossary", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    return None


def load(path: Path, validate: bool = True) -> Glossary:
    """Read a glossary.yaml. The schema's own validation (scripts/make_glossary.py) runs when
    the script is found; the reader adds the checks it depends on. Raises GlossaryError when the
    file cannot be used."""
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise GlossaryError(f"{path}: not a glossary (no list of entries)")
    errors: list[str] = []
    if validate:
        mod = _make_glossary_module(path)
        if mod is not None:
            errors.extend(mod.validate(data, path, None))
    entries = data["entries"]
    by_id: dict[str, dict[str, Any]] = {}
    for e in entries:
        if "id" not in e or "kind" not in e:
            raise GlossaryError(f"{path}: an entry without id or kind: {e!r}")
        if e["id"] in by_id:
            raise GlossaryError(f"{path}: duplicate id {e['id']!r}")
        by_id[e["id"]] = e
    placeholders = {str(k): str(v) for k, v in (data.get("placeholders") or {}).items()}
    literals = {str(k): [str(x) for x in v] for k, v in (data.get("literals") or {}).items()}
    if not placeholders:
        errors.append("no `placeholders` table: index letters in templates match only themselves")
    return Glossary(path, data, entries, by_id, placeholders, literals, errors)


# -- TeX math tokens --------------------------------------------------------------------------


@dataclass(frozen=True)
class Tok:
    kind: str      # cs (control word), sym (control symbol), open, close, sup, sub, prime, space, char
    text: str
    start: int
    end: int

    @property
    def name(self) -> str:
        return self.text[1:] if self.kind in ("cs", "sym") else ""


_TOK_RE = re.compile(r"\\[A-Za-z]+|\\.|%[^\n]*\n?|\s+|.", re.S)


def tokenize(tex: str) -> list[Tok]:
    out = []
    for m in _TOK_RE.finditer(tex):
        s = m.group(0)
        if s.startswith("\\"):
            kind = "cs" if len(s) > 1 and s[1].isalpha() else "sym"
        elif s.startswith("%") or s.isspace():
            kind = "space"
        else:
            kind = {"{": "open", "}": "close", "^": "sup", "_": "sub", "'": "prime"}.get(s, "char")
        out.append(Tok(kind, s, m.start(), m.end()))
    return out


GREEK = set("""alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa
    varkappa lambda mu nu xi omicron pi varpi rho varrho sigma varsigma tau upsilon phi varphi chi
    psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega varGamma varDelta
    varTheta varLambda varXi varPi varSigma varUpsilon varPhi varPsi varOmega ell imath jmath
    """.split())
FONTS = {"mathbf": "bf", "boldsymbol": "bf", "pmb": "bf", "bm": "bf", "mathcal": "cal",
         "mathbb": "bb", "mathrm": "rm", "mathit": "it", "mathsf": "sf", "mathfrak": "frak",
         "mathscr": "scr", "mathtt": "tt"}
ACCENTS = {"hat": "hat", "widehat": "hat", "tilde": "tilde", "widetilde": "tilde", "bar": "bar",
           "overline": "bar", "mathring": "ring", "vec": "vec", "dot": "dot", "ddot": "ddot",
           "check": "check", "breve": "breve", "acute": "acute", "grave": "grave",
           "overrightarrow": "rarrow", "overleftarrow": "larrow",
           "overleftrightarrow": "lrarrow", "underline": "underline"}
SIZES = {"big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr",
         "Biggl", "Biggr", "bigm", "Bigm", "biggm", "Biggm", "left", "right", "middle"}
SPACES = {",", ";", ":", "!", " ", "quad", "qquad", "enspace", "thinspace", "medspace",
          "thickspace", "negthinspace", "negmedspace", "negthickspace", "nobreak", "allowbreak",
          "displaystyle", "textstyle", "scriptstyle", "scriptscriptstyle", "limits", "nolimits"}
# Commands whose arguments are not math to search: (number of arguments skipped).
SKIP_ARGS = {"text": 1, "textbf": 1, "textit": 1, "textrm": 1, "textsf": 1, "texttt": 1,
             "textup": 1, "emph": 1, "mbox": 1, "hbox": 1, "label": 1, "tag": 1, "hspace": 1,
             "vspace": 1, "phantom": 1, "hphantom": 1, "vphantom": 1, "color": 1,
             "operatorname": 1, "rule": 2, "kern": 0, "mkern": 0}
# Commands whose first argument is not math but whose second is.
FIRST_ARG_SKIP = {"href", "htmlId", "htmlClass", "htmlData", "htmlStyle", "textcolor"}
TABULAR_ENVS = {"array", "tabular", "alignedat", "alignat", "alignat*"}
POWERS = re.compile(r"^(-?[0-9]+(/[0-9]+)?|\\intercal|\\top|\\prime)$")


def group_end(toks: list[Tok], i: int) -> int:
    """Index of the close token matching the open token at i (len(toks) if unbalanced)."""
    depth = 0
    for k in range(i, len(toks)):
        if toks[k].kind == "open":
            depth += 1
        elif toks[k].kind == "close":
            depth -= 1
            if depth == 0:
                return k
    return len(toks)


def skip_spaces(toks: list[Tok], i: int, j: int | None = None) -> int:
    j = len(toks) if j is None else j
    while i < j and toks[i].kind == "space":
        i += 1
    return i


def read_arg(toks: list[Tok], i: int, j: int | None = None) -> tuple[int, int, int] | None:
    """An argument at i (after spaces): (inner start, inner end, next index) or None."""
    j = len(toks) if j is None else j
    i = skip_spaces(toks, i, j)
    if i >= j:
        return None
    if toks[i].kind == "open":
        k = group_end(toks, i)
        return i + 1, min(k, j), min(k + 1, j)
    if toks[i].kind == "close":
        return None
    return i, i + 1, i + 1


def skip_optional(toks: list[Tok], i: int, j: int) -> int:
    """Skip an optional ``[...]`` argument at i (after spaces)."""
    k = skip_spaces(toks, i, j)
    if k < j and toks[k].text == "[":
        for m in range(k + 1, j):
            if toks[m].text == "]":
                return m + 1
    return i


# -- macros -----------------------------------------------------------------------------------


@dataclass
class Macro:
    body: str
    nargs: int
    role: str = "other"      # atom (stands for a symbol), script (expands to ^.. or _..), other


class Macros:
    """The document's macros, as KaTeX gets them (mathrender.collect_macros), with what each
    stands for: a symbol, a script, or something else."""

    def __init__(self, table: dict[str, str]):
        self.table: dict[str, Macro] = {}
        for name, body in table.items():
            if "\\html" in body or not name.startswith("\\"):
                continue
            n = max((int(d) for d in re.findall(r"#([1-9])", body)), default=0)
            self.table[name[1:]] = Macro(body, n)
        for name, m in self.table.items():
            m.role = self._role(m)

    def _role(self, m: Macro) -> str:
        body = re.sub(r"#[1-9]", "x", m.body)
        toks = [t for t in self.expand(tokenize(body)) if t.kind != "space"]
        if not toks:
            return "other"
        if toks[0].kind in ("sup", "sub"):
            return "script"
        p = AtomParser(toks)
        a = p.parse_head(0, len(toks))
        if a is not None and skip_spaces(toks, a[1]) == len(toks):
            return "atom"
        return "other"

    def get(self, name: str) -> Macro | None:
        return self.table.get(name)

    def expand(self, toks: list[Tok], depth: int = 0) -> list[Tok]:
        if depth > 8:
            return toks
        out: list[Tok] = []
        i = 0
        changed = False
        while i < len(toks):
            t = toks[i]
            m = self.table.get(t.name) if t.kind == "cs" else None
            if m is None:
                out.append(t)
                i += 1
                continue
            body = m.body
            i += 1
            for k in range(1, m.nargs + 1):
                arg = read_arg(toks, i)
                if arg is None:
                    break
                a, b, i = arg
                body = body.replace(f"#{k}", "{" + "".join(x.text for x in toks[a:b]) + "}")
            out.extend(tokenize(body))
            changed = True
        return self.expand(out, depth + 1) if changed else out


# -- atoms ------------------------------------------------------------------------------------

Seq = tuple  # a canonical token sequence: tuple of strings


@dataclass(frozen=True)
class Atom:
    base: str
    sub: Seq | None = None
    sup: Seq | None = None
    primes: int = 0
    args: tuple | None = None      # each an Atom or a Seq
    open: str = ""                  # "(" or "[" for an argument list

    def key(self) -> str:
        s = self.base
        if self.sub is not None:
            s += "_{" + " ".join(self.sub) + "}"
        if self.sup is not None:
            s += "^{" + " ".join(self.sup) + "}"
        s += "'" * self.primes
        if self.args is not None:
            s += self.open + ", ".join(a.key() if isinstance(a, Atom) else " ".join(a)
                                       for a in self.args) + {"(": ")", "[": "]"}[self.open]
        return s


class AtomParser:
    """Reads atoms from a token list that has been macro-expanded (canonical forms)."""

    def __init__(self, toks: list[Tok]):
        self.toks = toks

    def units(self, i: int, j: int, top_commas: bool = True) -> list[str]:
        """The canonical units of a token range: braces flattened, spacing and delimiter sizes
        dropped, font and accent groups as one unit, nested scripts kept as tokens."""
        toks = self.toks
        out: list[str] = []
        while i < j:
            t = toks[i]
            if t.kind == "space" or (t.kind in ("cs", "sym") and (t.name in SPACES or
                                                                   t.name in SIZES)):
                i += 1
                continue
            if t.kind == "open":
                k = min(group_end(toks, i), j)
                out.extend(self.units(i + 1, k, top_commas=False))
                i = k + 1
                continue
            if t.kind in ("sup", "sub"):
                arg = read_arg(toks, i + 1, j)
                out.append("^" if t.kind == "sup" else "_")
                if arg is None:
                    i += 1
                    continue
                out += ["{"] + self.units(arg[0], arg[1], top_commas=False) + ["}"]
                i = arg[2]
                continue
            if t.kind == "cs" and (t.name in FONTS or t.name in ACCENTS):
                arg = read_arg(toks, i + 1, j)
                if arg is None:
                    out.append(t.text)
                    i += 1
                    continue
                inner = "".join(self.units(arg[0], arg[1], top_commas=False))
                tag = FONTS.get(t.name) or ACCENTS[t.name]
                out.append(f"{tag}({inner})")
                i = arg[2]
                continue
            if t.kind == "cs" and t.name in SKIP_ARGS and SKIP_ARGS[t.name]:
                arg = read_arg(toks, i + 1, j)
                if arg is None:
                    i += 1
                    continue
                out.append(f"{t.name}({''.join(x.text for x in toks[arg[0]:arg[1]])})")
                i = arg[2]
                continue
            if t.kind == "prime":
                out.append("'")
            elif t.text == "," and top_commas:
                pass
            else:
                out.append(t.text)
            i += 1
        return out

    def parse_base(self, i: int, j: int) -> tuple[str, int] | None:
        toks = self.toks
        if i >= j:
            return None
        t = toks[i]
        if t.kind == "char" and len(t.text) == 1 and t.text.isascii() and t.text.isalpha():
            return t.text, i + 1
        if t.kind == "cs" and t.name in GREEK:
            return t.text, i + 1
        if t.kind == "cs" and (t.name in FONTS or t.name in ACCENTS):
            arg = read_arg(toks, i + 1, j)
            if arg is None:
                return None
            if t.name in ACCENTS:
                sub = AtomParser(toks)
                inner_a = sub.parse_head(skip_spaces(toks, arg[0], arg[1]), arg[1])
                if inner_a is not None and inner_a[0].sub is None and inner_a[0].sup is None \
                        and skip_spaces(toks, inner_a[1], arg[1]) == arg[1]:
                    inner = inner_a[0].base
                else:
                    inner = "".join(self.units(arg[0], arg[1], top_commas=False))
                return f"{ACCENTS[t.name]}({inner})", arg[2]
            inner = "".join(self.units(arg[0], arg[1], top_commas=False))
            return f"{FONTS[t.name]}({inner})", arg[2]
        return None

    def parse_head(self, i: int, j: int) -> tuple[Atom, int] | None:
        """A base and its scripts at i: (atom, next index), or None. A second superscript that
        is a power (``\\VAt^2`` once expanded) is dropped from the canonical form."""
        b = self.parse_base(i, j)
        if b is None:
            return None
        base, i = b
        sub = sup = None
        primes = 0
        toks = self.toks
        while True:
            k = skip_spaces(toks, i, j)
            if k >= j:
                break
            t = toks[k]
            if t.kind == "prime":
                primes += 1
                i = k + 1
                continue
            if t.kind not in ("sup", "sub"):
                break
            arg = read_arg(toks, k + 1, j)
            if arg is None:
                break
            seq = tuple(self.units(arg[0], arg[1]))
            if t.kind == "sub":
                if sub is not None:
                    return None
                sub = seq
            else:
                if sup is not None:
                    if not POWERS.match("".join(seq)):
                        return None
                else:
                    sup = seq
            i = arg[2]
        return Atom(base, sub, sup, primes), i

    def parse_args(self, i: int, j: int) -> tuple[tuple, str, int] | None:
        """An argument list at i: ``(a, b)`` or ``[a]``, optionally sized (``\\big(``)."""
        toks = self.toks
        k = skip_spaces(toks, i, j)
        if k < j and toks[k].kind in ("cs", "sym") and toks[k].name in SIZES:
            k = skip_spaces(toks, k + 1, j)
        if k >= j or toks[k].text not in ("(", "["):
            return None
        opener = toks[k].text
        closer = ")" if opener == "(" else "]"
        depth = 0
        parts: list[tuple[int, int]] = []
        start = k + 1
        m = k
        while m < j:
            t = toks[m]
            if t.kind == "open":
                m = group_end(toks, m) + 1
                continue
            if t.text in ("(", "["):
                depth += 1
            elif t.text in (")", "]"):
                depth -= 1
                if depth == 0:
                    if t.text != closer:
                        return None
                    end = m
                    # a size command just before the closer belongs to the delimiter
                    parts.append((start, end))
                    args = []
                    for a, b in parts:
                        a = skip_spaces(toks, a, b)
                        h = self.parse_head(a, b) if a < b else None
                        whole = h is not None and \
                            skip_spaces(toks, self._strip_size(h[1], b), b) == b
                        # an argument with scripts or a non-letter base is an atom; a bare
                        # letter stays a sequence, so that placeholders apply to it
                        if whole and (h[0].sub is not None or h[0].sup is not None
                                      or len(h[0].base) > 1):
                            args.append(h[0])
                        else:
                            args.append(tuple(u for u in self.units(a, b)))
                    return tuple(args), opener, m + 1
            elif t.text == "," and depth == 1:
                parts.append((start, m))
                start = m + 1
            m += 1
        return None

    def _strip_size(self, i: int, j: int) -> int:
        k = skip_spaces(self.toks, i, j)
        if k < j and self.toks[k].kind in ("cs", "sym") and self.toks[k].name in SIZES:
            return k + 1
        return i

    def parse_atom(self, i: int, j: int, with_args: bool = True) -> tuple[Atom, int] | None:
        h = self.parse_head(i, j)
        if h is None:
            return None
        atom, k = h
        if with_args:
            a = self.parse_args(k, j)
            if a is not None:
                return replace(atom, args=a[0], open=a[1]), a[2]
        return atom, k


# -- templates --------------------------------------------------------------------------------


@dataclass
class Template:
    entry: str
    source: str                 # the template as written in the YAML
    atom: Atom
    score: int
    hits: int = 0


def split_top(tex: str, sep: str = ",") -> list[str]:
    parts, depth, cur = [], 0, []
    i = 0
    while i < len(tex):
        c = tex[i]
        if c == "\\" and i + 1 < len(tex):
            cur.append(tex[i:i + 2])
            i += 2
            continue
        if c in "{([":
            depth += 1
        elif c in "})]":
            depth -= 1
        if c == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


_BARS = re.compile(r"^\s*(?:\\(?:big|Big|bigg|Bigg|left)l?\s*)?\|(.*?)(?:\\(?:big|Big|bigg|Bigg|"
                   r"right)r?\s*)?\|\s*$", re.S)


class SymbolMatcher:
    """The templates of a glossary, and the wrapping of the symbols of formulas (design 6.2)."""

    def __init__(self, gl: Glossary, macros: dict[str, str]):
        self.gl = gl
        self.macros = Macros(macros)
        self.templates: list[Template] = []
        self.by_base: dict[str, list[Template]] = collections.defaultdict(list)
        self.not_templates: list[dict[str, str]] = []
        self.excluded: list[dict[str, Any]] = []
        self.letters = {kind: gl.letters_of(kind) for kind in set(gl.placeholders.values())}
        self.parent_letters = self.letters.get("origin", set())
        self.index_letters = gl.index_letters
        # what was found, for build.json
        self.unmatched: dict[str, dict[str, Any]] = {}
        self.ambiguous: dict[str, dict[str, Any]] = {}
        self.by_specificity: dict[str, dict[str, Any]] = {}
        self.by_power: dict[str, dict[str, Any]] = {}
        self.wrapped = 0
        self.atoms = 0
        self.formulas_wrapped: set[Any] = set()
        self.counting = True
        for e in gl.entries:
            forms = ([e["symbol"]] if e.get("symbol") else []) + list(e.get("forms") or [])
            if e["kind"] in EXCLUDED_KINDS:
                if forms:
                    self.excluded.append({"entry": e["id"], "kind": e["kind"], "templates": forms})
                continue
            for f in forms:
                self._add_template(e["id"], f)
        self.arg_bases = {t.atom.base for t in self.templates if t.atom.args is not None}

    # -- templates ---------------------------------------------------------------------------

    def canonical(self, tex: str, with_args: bool = True) -> Atom | None:
        toks = [t for t in self.macros.expand(tokenize(tex))]
        p = AtomParser(toks)
        i = skip_spaces(toks, 0)
        a = p.parse_atom(i, len(toks), with_args=with_args)
        if a is None or skip_spaces(toks, a[1]) != len(toks):
            return None
        return a[0]

    def _add_template(self, entry: str, tex: str) -> None:
        parts = [tex] if tex.lstrip().startswith(("(", "\\big(", "\\left(")) else split_top(tex)
        for part in parts:
            m = _BARS.match(part)
            inner = m.group(1) if m else part
            atom = self.canonical(inner)
            if atom is None:
                self.not_templates.append({
                    "entry": entry, "template": part,
                    "reason": "not a single symbol (a relation, an expression or a tuple); "
                              "never wrapped"})
                continue
            t = Template(entry, part, atom, self._score(atom))
            self.templates.append(t)
            self.by_base[atom.base].append(t)

    def _score(self, atom: Atom) -> int:
        lit = 1
        occ: collections.Counter = collections.Counter()

        def seq(s: Seq | None) -> None:
            nonlocal lit
            for u in s or ():
                if u in self.gl.placeholders:
                    occ[u] += 1
                else:
                    lit += 1

        def walk(a: Atom) -> None:
            nonlocal lit
            seq(a.sub)
            seq(a.sup)
            lit += a.primes
            for x in a.args or ():
                if isinstance(x, Atom):
                    lit += 1
                    walk(x)
                else:
                    seq(x)

        walk(atom)
        repeats = sum(c - 1 for c in occ.values())
        return 2 * lit + sum(occ.values()) + repeats + (1 if atom.args is not None else 0)

    # -- matching ----------------------------------------------------------------------------

    def _spans(self, d: Seq, i: int, kind: str) -> list[int]:
        """Ends of the spans of d starting at i that are one index of the given type, longest
        first: a letter of the type (a placeholder or a literal), with primes; for an
        individual also a parent, ``m(i)`` or ``u(j)``; for a generation also a generation with
        a subscript (``t_i``, ``\\hat{t}_{ij}``), an offset (``t+1``) or a number."""
        if i >= len(d):
            return []
        ends: list[int] = []
        letters = self.letters.get(kind, set())
        u = d[i]

        def primed(e: int) -> list[int]:
            out = [e]
            while e < len(d) and d[e] == "'":
                e += 1
                out.append(e)
            return out[::-1]

        if kind == "individual" and u in self.parent_letters and i + 1 < len(d) and d[i + 1] == "(":
            depth = 0
            for k in range(i + 1, len(d)):
                if d[k] == "(":
                    depth += 1
                elif d[k] == ")":
                    depth -= 1
                    if depth == 0:
                        if any(e == k for e in self._spans(d, i + 2, "individual")):
                            ends.append(k + 1)
                        break
        if kind == "generation":
            heads = []
            if u in letters or u in {f"hat({x})" for x in letters}:
                e = i + 1
                heads.append(e)
                if e + 1 < len(d) and d[e] == "_" and d[e + 1] == "{":
                    depth = 0
                    for k in range(e + 1, len(d)):
                        depth += {"{": 1, "}": -1}.get(d[k], 0)
                        if depth == 0:
                            heads.append(k + 1)
                            break
            for e in sorted(heads, reverse=True):
                if e + 1 < len(d) and d[e] in ("+", "-") and d[e + 1].isdigit():
                    ends.append(e + 2)
                ends.append(e)
            if u.isdigit():
                ends.append(i + 1)
            return sorted(set(ends), reverse=True)
        if u in letters:
            ends.extend(primed(i + 1))
        return sorted(set(ends), reverse=True)

    def _seq(self, t: Seq, d: Seq, ti: int, di: int, bind: dict) -> Iterator[dict]:
        if ti == len(t):
            if di == len(d):
                yield bind
            return
        u = t[ti]
        kind = self.gl.placeholders.get(u)
        if kind is not None:
            for end in self._spans(d, di, kind):
                val = d[di:end]
                if u in bind and bind[u] != val:
                    continue
                yield from self._seq(t, d, ti + 1, end, {**bind, u: val})
            return
        if di < len(d) and d[di] == u:
            yield from self._seq(t, d, ti + 1, di + 1, bind)

    def _slot(self, t: Any, d: Any, bind: dict) -> Iterator[dict]:
        if t is None or d is None:
            if t is None and d is None:
                yield bind
            return
        if isinstance(t, Atom) and isinstance(d, Atom):
            yield from self._atom(t, d, bind)
        elif not isinstance(t, Atom) and not isinstance(d, Atom):
            yield from self._seq(t, d, 0, 0, bind)

    def _atom(self, t: Atom, d: Atom, bind: dict) -> Iterator[dict]:
        if t.base != d.base:
            return
        # A bare index letter also stands for its primed versions (k matches k').
        bare = t.sub is None and t.sup is None and t.args is None and not t.primes
        if t.primes != d.primes and not (bare and t.base in self.gl.placeholders):
            return
        if t.args is not None and (d.args is None or len(d.args) != len(t.args)
                                   or d.open != t.open):
            return
        slots = [(t.sub, d.sub), (t.sup, d.sup)] + list(zip(t.args or (), d.args or ()))

        def go(k: int, b: dict) -> Iterator[dict]:
            if k == len(slots):
                yield b
                return
            for b2 in self._slot(slots[k][0], slots[k][1], b):
                yield from go(k + 1, b2)

        yield from go(0, bind)

    def matches(self, atom: Atom) -> list[Template]:
        return [t for t in self.by_base.get(atom.base, ())
                if next(self._atom(t.atom, atom, {}), None) is not None]

    def decide(self, atom: Atom) -> tuple[str | None, str, list[Template]]:
        """(entry id or None, how, candidates): how is 'match', 'specificity', 'power',
        'ambiguous' or 'none'. Candidates are the best template of each matching entry."""
        how = "match"
        cands = self.matches(atom)
        if not cands and atom.sup is not None and POWERS.match("".join(atom.sup)):
            cands = self.matches(replace(atom, sup=None))
            how = "power"
        if not cands:
            return None, "none", []
        self._last = cands
        best: dict[str, Template] = {}
        for t in cands:
            if t.entry not in best or t.score > best[t.entry].score:
                best[t.entry] = t
        top = max(t.score for t in best.values())
        winners = [t for t in best.values() if t.score == top]
        if len(winners) > 1:
            return None, "ambiguous", sorted(best.values(), key=lambda t: -t.score)
        if len(best) > 1:
            how = "specificity" if how == "match" else how
        return winners[0].entry, how, sorted(best.values(), key=lambda t: -t.score)

    # -- formulas ----------------------------------------------------------------------------

    def _note(self, table: dict, key: str, where: str, **extra: Any) -> None:
        if not self.counting:
            return
        r = table.setdefault(key, {"atom": key, "count": 0, "first": where, **extra})
        r["count"] += 1

    def wrap(self, tex: str, where: str = "", fid: Any = None) -> str:
        """The formula with every matched symbol wrapped in a glossary group."""
        toks = tokenize(tex)
        edits: list[tuple[int, int, str]] = []
        self._scan(toks, 0, len(toks), False, edits, where, tex)
        if not edits:
            return tex
        if self.counting and fid is not None:
            self.formulas_wrapped.add(fid)
        out = []
        last = 0
        for a, b, eid in sorted(edits):
            out.append(tex[last:a])
            out.append("{\\mathord{\\htmlData{gloss=" + eid + "}{" + tex[a:b] + "}}}")
            last = b
        out.append(tex[last:])
        return "".join(out)

    def _raw_head(self, toks: list[Tok], i: int, j: int) -> tuple[int, int] | None:
        """The ends of the base and of the scripts of an atom starting at i, in raw (unexpanded)
        tokens."""
        t = toks[i]
        if t.kind == "char" and len(t.text) == 1 and t.text.isascii() and t.text.isalpha():
            k = i + 1
        elif t.kind == "cs" and t.name in GREEK:
            k = i + 1
        elif t.kind == "cs" and (t.name in FONTS or t.name in ACCENTS):
            arg = read_arg(toks, i + 1, j)
            if arg is None:
                return None
            k = arg[2]
        elif t.kind == "cs" and (m := self.macros.get(t.name)) is not None and m.role == "atom":
            k = i + 1
            for _ in range(m.nargs):
                arg = read_arg(toks, k, j)
                if arg is None:
                    return None
                k = arg[2]
        else:
            return None
        base_end = k
        while True:
            n = skip_spaces(toks, k, j)
            if n >= j:
                return base_end, k
            t = toks[n]
            if t.kind == "prime":
                k = n + 1
            elif t.kind in ("sup", "sub"):
                arg = read_arg(toks, n + 1, j)
                if arg is None:
                    return base_end, k
                k = arg[2]
            elif t.kind == "cs" and (m := self.macros.get(t.name)) is not None and \
                    m.role == "script":
                k = n + 1
                for _ in range(m.nargs):
                    arg = read_arg(toks, k, j)
                    if arg is None:
                        return base_end, k
                    k = arg[2]
            else:
                return base_end, k

    def _scan(self, toks: list[Tok], i: int, j: int, in_script: bool,
              edits: list[tuple[int, int, str]], where: str, tex: str) -> None:
        while i < j:
            t = toks[i]
            if t.kind == "space":
                i += 1
            elif t.kind == "open":
                k = min(group_end(toks, i), j)
                self._scan(toks, i + 1, k, in_script, edits, where, tex)
                i = k + 1
            elif t.kind in ("sup", "sub"):
                arg = read_arg(toks, i + 1, j)
                if arg is None:
                    i += 1
                    continue
                self._scan(toks, arg[0], arg[1], True, edits, where, tex)
                i = arg[2]
            elif t.kind == "cs" and t.name in SKIP_ARGS:
                k = i + 1
                if k < j and toks[k].text == "*":
                    k += 1
                for _ in range(SKIP_ARGS[t.name]):
                    arg = read_arg(toks, k, j)
                    if arg is None:
                        break
                    k = arg[2]
                i = k
            elif t.kind == "cs" and t.name in FIRST_ARG_SKIP:
                arg = read_arg(toks, i + 1, j)
                i = arg[2] if arg else i + 1
            elif t.kind == "cs" and t.name in ("begin", "end"):
                arg = read_arg(toks, i + 1, j)
                if arg is None:
                    i += 1
                    continue
                env = "".join(x.text for x in toks[arg[0]:arg[1]])
                i = arg[2]
                if t.name == "begin" and env in TABULAR_ENVS:
                    arg = read_arg(toks, i, j)
                    i = arg[2] if arg else i
            elif t.kind == "sym" and t.name == "\\":
                k = i + 1
                if k < j and toks[k].text == "*":
                    k += 1
                i = skip_optional(toks, k, j)
            elif t.kind in ("cs", "sym") and t.name in SIZES:
                i = skip_spaces(toks, i + 1, j) + 1
            elif (h := self._raw_head(toks, i, j)) is not None:
                i = self._atom_at(toks, i, h[0], h[1], j, in_script, edits, where, tex)
            else:
                i += 1

    def _atom_at(self, toks: list[Tok], i: int, base_end: int, k: int, j: int, in_script: bool,
                 edits: list[tuple[int, int, str]], where: str, tex: str) -> int:
        a, b = toks[i].start, toks[k - 1].end
        head = tex[a:b]
        atom = self.canonical(head, with_args=False)
        if atom is None:
            return k
        if atom.base in self.arg_bases:
            p = AtomParser(self.macros.expand(toks[k:j]))
            args = p.parse_args(0, len(p.toks))
            if args is not None:
                atom = replace(atom, args=args[0], open=args[1])
        bare_index = (atom.base in self.index_letters and atom.sub is None and atom.sup is None
                      and atom.args is None)
        if in_script and bare_index:
            return k
        if self.counting:
            self.atoms += 1
        eid, how, cands = self.decide(atom)
        if eid is not None:
            edits.append((a, b, eid))
            if self.counting:
                self.wrapped += 1
                for t in self._last:
                    if t.entry == eid:
                        t.hits += 1
            if how == "specificity":
                self._note(self.by_specificity, atom.key(), where, chosen=eid,
                           others=[t.entry for t in cands if t.entry != eid])
            elif how == "power":
                self._note(self.by_power, atom.key(), where, chosen=eid)
            return k
        if how == "ambiguous":
            self._note(self.ambiguous, atom.key(), where,
                       candidates=[{"entry": t.entry, "template": t.source} for t in cands])
        elif not atom.base.startswith("rm("):
            self._note(self.unmatched, atom.key(), where)
        # An unmatched atom's scripts may hold symbols of their own (\lambda^{t_i - t}).
        self._scan(toks, base_end, k, True, edits, where, tex)
        return k

    # -- report ------------------------------------------------------------------------------

    def report(self) -> dict[str, Any]:
        per_entry: dict[str, list[Template]] = collections.defaultdict(list)
        for t in self.templates:
            per_entry[t.entry].append(t)
        no_hits = [{"entry": t.entry, "template": t.source} for t in self.templates
                   if t.hits == 0]
        entries_no_formula = [e for e, ts in per_entry.items() if all(t.hits == 0 for t in ts)]

        def rows(d: dict) -> list[dict]:
            return sorted(d.values(), key=lambda r: (-r["count"], r["atom"]))

        return {
            "templates": len(self.templates),
            "entries_with_templates": len(per_entry),
            "atoms": self.atoms,
            "wrapped": self.wrapped,
            "formulas_with_symbols": len(self.formulas_wrapped),
            "ambiguous": rows(self.ambiguous),
            "resolved_by_specificity": rows(self.by_specificity),
            "matched_without_power": rows(self.by_power),
            "unmatched": rows(self.unmatched),
            "templates_without_match": no_hits,
            "entries_without_match": entries_no_formula,
            "not_templates": self.not_templates,
            "excluded": self.excluded,
        }


# -- terms in prose ---------------------------------------------------------------------------

_SEP = r"[\s\-\u2010\u2011\u2013]+"


def text_field_plain(s: str) -> str:
    """A text field of the YAML as plain words (for terms and aliases)."""
    s = re.sub(r"\\emph\{([^{}]*)\}", r"\1", s)
    s = s.replace("---", "\u2014").replace("--", "\u2013").replace("``", "\u201c") \
        .replace("''", "\u201d").replace("~", "\u00a0")
    return " ".join(s.split())


def term_variants(e: dict[str, Any]) -> list[str]:
    out = []
    for s in [e.get("term")] + list(e.get("aliases") or []):
        if not s or "$" in s:
            continue
        s = text_field_plain(s)
        out.append(s)
        short = re.sub(r"\s*\([^()]*\)\s*$", "", s)
        if short != s and short:
            out.append(short)
    return out


def _variant_regex(v: str) -> str:
    words = [w for w in re.split(_SEP, v) if w]
    last = words[-1]
    plural = "(?:s|es)?"
    if not last.isupper() and len(last) > 3 and last.lower().endswith("s") and \
            not last.lower().endswith(("ss", "is", "us")):
        words[-1] = last[:-1]
    body = _SEP.join(re.escape(w) for w in words)
    return rf"(?<![\w]){body}{plural}(?![\w])"


@dataclass
class TermReport:
    homes: dict[str, str] = field(default_factory=dict)        # entry -> where
    home_missing: list[str] = field(default_factory=list)
    occurrences: collections.Counter = field(default_factory=collections.Counter)
    duplicates: list[dict[str, Any]] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "homes": len(self.homes),
            "home_missing": self.home_missing,
            "occurrences": sum(self.occurrences.values()),
            "entries_marked": len(self.occurrences),
            "most_marked": [{"entry": k, "count": v} for k, v in self.occurrences.most_common(15)],
            "same_words_two_entries": self.duplicates,
        }


class TermMatcher:
    """Terms in prose (design 6.3), recorded on the tree as attributes."""

    SKIP = {"math", "display", "subequations", "ref", "cite", "note", "code", "anchor",
            "glossary", "bibliography", "figure_body"}

    def __init__(self, gl: Glossary):
        self.gl = gl
        owners: dict[str, list[str]] = collections.defaultdict(list)
        self.variants: list[tuple[str, str]] = []
        for e in gl.entries:
            if e["kind"] in EXCLUDED_KINDS:
                continue
            for v in term_variants(e):
                key = self.norm(v)
                if e["id"] not in owners[key]:
                    owners[key].append(e["id"])
                    self.variants.append((v, e["id"]))
        self.report = TermReport()
        self.ambiguous_keys = {k for k, ids in owners.items() if len(ids) > 1}
        for k in sorted(self.ambiguous_keys):
            self.report.duplicates.append({"words": k, "entries": owners[k]})
        self.variants = [(v, eid) for v, eid in self.variants
                         if self.norm(v) not in self.ambiguous_keys]
        self.variants.sort(key=lambda x: -len(x[0]))
        self.regex = re.compile("|".join(f"({_variant_regex(v)})" for v, _ in self.variants),
                                re.I) if self.variants else None
        self.home_res = {}
        for e in gl.entries:
            if e.get("introduced_as") and e["kind"] not in EXCLUDED_KINDS:
                vs = [v for v in term_variants(e) if self.norm(v) not in self.ambiguous_keys]
                if vs:
                    self.home_res[e["id"]] = re.compile(
                        "^(?:" + "|".join(_variant_regex(v) for v in vs) + ")$", re.I)

    @staticmethod
    def norm(s: str) -> str:
        return re.sub(_SEP, " ", s.lower()).strip()

    def prose(self, n: Node) -> Iterator[Node]:
        """The nodes of running text, in document order: not headings, box names, formulas,
        references, author's notes or deleted text."""
        if n.type in self.SKIP or (n.type == "revision" and n.get("kind") == "remove"):
            return
        yield n
        if n.type == "box":
            for k in ("justification", "related", "bundles"):
                for c in n.get(k) or []:
                    yield from self.prose(c)
        elif n.type == "float":
            for c in n.get("caption") or []:
                yield from self.prose(c)
        for c in n.children:
            yield from self.prose(c)

    def run(self, root: Node) -> TermReport:
        # Homes first: the first bold (italic) span of each bold (emphasized) entry.
        want = {"strong": "bold", "emph": "emphasis"}
        for n in self.prose(root):
            if n.type not in want:
                continue
            text = " ".join(plain_text(n.children).split())
            for eid, rx in self.home_res.items():
                if eid in self.report.homes or self.gl.by_id[eid]["introduced_as"] != want[n.type]:
                    continue
                if rx.match(text):
                    n["gloss_home"] = eid
                    self.report.homes[eid] = text
                    break
        self.report.home_missing = [eid for eid in self.home_res if eid not in self.report.homes]
        inside_home: set[int] = set()
        for n in self.prose(root):
            if n.get("gloss_home"):
                inside_home.update(id(x) for x in n.walk())
            elif n.type == "text" and id(n) not in inside_home:
                self._text(n)
        return self.report

    def _text(self, n: Node) -> None:
        if self.regex is None:
            return
        found = []
        for m in self.regex.finditer(n["text"]):
            eid = self.variants[m.lastindex - 1][1]
            found.append([m.start(), m.end(), eid])
            self.report.occurrences[eid] += 1
        if found:
            n["terms"] = found


def text_html(n: Node, esc: Callable[[str], str]) -> str:
    """A text node with its marked terms (from TermMatcher) as glossary triggers."""
    text = n["text"]
    terms = n.get("terms")
    if not terms:
        return esc(text)
    out, last = [], 0
    for a, b, eid in terms:
        out.append(esc(text[last:a]))
        out.append(f'<span class="term" data-gloss="{htmlmod.escape(eid, quote=True)}">'
                   f'{esc(text[a:b])}</span>')
        last = b
    out.append(esc(text[last:]))
    return "".join(out)


def home_html(n: Node, inner: str) -> str:
    eid = htmlmod.escape(n["gloss_home"], quote=True)
    return f'<span class="term home" data-gloss="{eid}">{inner}</span>'


# -- text fields, the data file and the appendix ----------------------------------------------


def rich_text(s: str, math: Callable[[str], str], box_href: Callable[[str, str], str | None]) -> str:
    """A text field of the YAML (the schema's LaTeX subset) as HTML; math via ``math(tex)``."""
    out = []
    parts = re.split(r"(?<!\\)\$", s)
    for k, part in enumerate(parts):
        if k % 2:
            out.append(math(part))
            continue
        part = re.sub(r"\s+", " ", part)
        h = htmlmod.escape(part, quote=False)
        h = h.replace("---", "\u2014").replace("--", "\u2013").replace("``", "\u201c") \
            .replace("''", "\u201d").replace("~", "\u00a0")
        h = re.sub(r"\\emph\{([^{}]*)\}", r"<em>\1</em>", h)

        def box(m: re.Match) -> str:
            kind = "assumption" if m.group(1) == "assumptionid" else "approximation"
            href = box_href(kind, m.group(2))
            label = f"[{htmlmod.escape(m.group(2))}]"
            if href is None:
                return f"<strong>{label}</strong>"
            return (f'<a class="ref boxref" href="#{htmlmod.escape(href, quote=True)}" '
                    f'data-ref="{htmlmod.escape(href, quote=True)}" data-ref-type="box">{label}</a>')

        h = re.sub(r"\\(assumptionid|approximationid)\{([^{}]*)\}", box, h)
        out.append(h)
    # Punctuation right after a formula, or an opening bracket right before it, stays on its line.
    joined = "".join(out).strip()
    return re.sub(r"([(\[\u2018\u201c]+\x00g\d+\x00[.,;:!?)\]\u2019\u201d]*|\x00g\d+\x00[.,;:!?)\]\u2019\u201d]+)",
                  r'<span class="g-nobr">\1</span>', joined)


# make_glossary.py's note, used when the script is not found beside the glossary.
DRAFT_NOTE = (r"Entries marked $^\dagger$ have definitions drafted for this glossary that the "
              r"author has not yet reviewed.")
LABEL_WORDS = {"eq": "Eq.", "sec": "Sec.", "app": "App.", "fig": "Fig.", "tab": "Tab."}
REF_TYPES = {"eq": "equation", "sec": "section", "app": "section", "fig": "figure",
             "tab": "table"}


class GlossaryPage:
    """What the glossary layer adds to the page: the data file and the appendix tables.

    ``typeset(items)`` takes ``[{"id", "tex", "display"}]`` and returns ``{id: html}`` (or an
    error string under ``id`` prefixed ``!``). ``labels`` is the converter's label table and
    ``ids`` the ids of the emitted page."""

    def __init__(self, gl: Glossary, matcher: SymbolMatcher | None,
                 labels: dict[str, dict[str, Any]], boxes: set[str]):
        self.gl = gl
        self.matcher = matcher
        self.labels = labels
        self.boxes = boxes            # "assumption.Id" / "approximation.Id"
        self.math_items: dict[str, dict[str, Any]] = {}
        self.html: dict[str, str] = {}
        self.errors: list[dict[str, str]] = []

    # math is collected first, typeset in one KaTeX run, then used
    def _m(self, tex: str, wrap: bool) -> str:
        key = f"g{len(self.math_items)}"
        t = tex
        if wrap and self.matcher is not None:
            old = self.matcher.counting
            self.matcher.counting = False
            try:
                t = self.matcher.wrap(tex)
            finally:
                self.matcher.counting = old
        self.math_items[key] = {"id": key, "tex": t, "display": False, "source": tex}
        return f"\x00{key}\x00"

    def _span(self, key: str) -> str:
        """Typeset glossary math in the article's markup for inline math (5.6)."""
        tex = htmlmod.escape(self.math_items[key]["source"], quote=True)
        return f'<span class="math" data-tex="{tex}">{self.html[key]}</span>'

    def box_href(self, kind: str, bid: str) -> str | None:
        h = f"{kind}.{bid}"
        return h if h in self.boxes else None

    def collect(self) -> None:
        """Every piece of glossary text, with placeholders where math goes."""
        self.parts: dict[str, dict[str, Any]] = {}
        for e in self.gl.entries:
            p: dict[str, Any] = {}
            p["symbol"] = self._m(e["symbol"], False) if e.get("symbol") else None
            notation = e.get("symbol")
            if notation and e.get("domain"):
                notation = f"{notation} \\in {e['domain']}"
            p["notation"] = self._m(notation, False) if notation else ""
            p["domain"] = self._m(e["domain"], False) if e.get("domain") else None
            p["forms"] = [self._m(f, False) for f in e.get("forms") or []]
            p["definition"] = rich_text(e["definition"], lambda t: self._m(t, True), self.box_href)
            p["term_html"] = rich_text(e["term"], lambda t: self._m(t, False),
                                       self.box_href) if e.get("term") else ""
            self.parts[e["id"]] = p
        doc = self.gl.data.get("document") or {}
        self.intro = rich_text(doc["intro"], lambda t: self._m(t, True), self.box_href) \
            if doc.get("intro") else ""
        # The words glossary.tex prints above the tables when there are draft entries.
        mod = _make_glossary_module(self.gl.path)
        note = getattr(mod, "DRAFT_NOTE", None) or DRAFT_NOTE
        self.draft_note = rich_text(note, lambda t: self._m(t, False), self.box_href)

    def fill(self, rendered: dict[str, str]) -> None:
        for key, item in self.math_items.items():
            h = rendered.get(key)
            if h is None or h.startswith("!"):
                self.errors.append({"tex": item["source"], "error": (h or "!missing")[1:]})
                h = f'<code class="tex">{htmlmod.escape(item["source"])}</code>'
            self.html[key] = h

    def sub(self, s: str | None) -> str | None:
        if s is None:
            return None
        return re.sub(r"\x00(g\d+)\x00", lambda m: self._span(m.group(1)), s)

    def home(self, e: dict[str, Any], term_homes: set[str], page_ids: set[str]) -> str | None:
        if e["id"] in term_homes:
            return None
        lab = e.get("label")
        return lab if lab and lab in page_ids else None

    def data_js(self, term_homes: set[str], page_ids: set[str]) -> str:
        entries = {}
        for e in self.gl.entries:
            p = self.parts[e["id"]]
            entries[e["id"]] = {
                "term": text_field_plain(e["term"]) if e.get("term") else "",
                "symbol": self.sub(p["symbol"]),
                "kind": e["kind"],
                "definition": self.sub(p["definition"]),
                "domain": self.sub(p["domain"]),
                "forms": [self.sub(f) for f in p["forms"]],
                "related": [r for r in e.get("related") or [] if r in self.gl.by_id],
                "draft": bool(e.get("draft")),
                "home": self.home(e, term_homes, page_ids),
                "aliases": [text_field_plain(a) for a in e.get("aliases") or []],
            }
        data = {
            "schema": SCHEMA,
            "document": (self.gl.data.get("document") or {}).get("id"),
            "order": [e["id"] for e in self.gl.entries],
            "kinds": [{"id": k["id"], "title": k.get("title", k["id"])}
                      for k in self.gl.data.get("kinds") or []],
            "entries": entries,
        }
        return "reader.register(\"glossary\", " + json.dumps(data, ensure_ascii=False) + ");\n"

    def where_html(self, label: str | None) -> str:
        if not label:
            return ""
        m = re.match(r"^(assumption|approximation)\.(.+)$", label)
        if m:
            href = self.box_href(m.group(1), m.group(2))
            if href is None:
                return f"<strong>[{htmlmod.escape(m.group(2))}]</strong>"
            return (f'<a class="ref boxref" href="#{htmlmod.escape(href, quote=True)}" '
                    f'data-ref="{htmlmod.escape(href, quote=True)}" data-ref-type="box">'
                    f'[{htmlmod.escape(m.group(2))}]</a>')
        prefix = label.split(":", 1)[0]
        lab = self.labels.get(label)
        if lab is None or prefix not in LABEL_WORDS:
            return htmlmod.escape(label)
        num = lab["number"] or ""
        text = f"({num})" if prefix == "eq" else num
        esc = htmlmod.escape(label, quote=True)
        return (f'{LABEL_WORDS[prefix]}\u00a0<a class="ref" href="#{esc}" data-ref="{esc}" '
                f'data-ref-type="{REF_TYPES[prefix]}">{htmlmod.escape(text)}</a>')

    def appendix_html(self) -> str:
        """The tables of the generated glossary.tex, rendered from the YAML itself (6.4)."""
        out = ['<div class="glossary-appendix" data-source="glossary.yaml">']
        if self.intro:
            out.append(f"<p>{self.sub(self.intro)}</p>")
        if any(e.get("draft") for e in self.gl.entries):
            out.append(f"<p>{self.sub(self.draft_note)}</p>")
        for kind in self.gl.data.get("kinds") or []:
            rows = [e for e in self.gl.entries if e["kind"] == kind["id"]]
            if not rows:
                continue
            kid = htmlmod.escape(kind["id"], quote=True)
            out.append(f'<section class="level-4 glossary-kind" id="glossary-{kid}" '
                       f'data-type="section"><h5><span class="sectitle">'
                       f'{htmlmod.escape(kind["title"])}</span></h5>')
            out.append('<table class="glossary-table"><thead><tr><th>Term</th><th>Notation</th>'
                       "<th>Meaning</th><th>Where</th></tr></thead><tbody>")
            for e in rows:
                p = self.parts[e["id"]]
                eid = htmlmod.escape(e["id"], quote=True)
                term = self.sub(p["term_html"]) or ""
                style = e.get("introduced_as")
                if term and style == "bold":
                    term = f"<strong>{term}</strong>"
                elif term and style == "emphasis":
                    term = f"<em>{term}</em>"
                if e.get("draft"):
                    term += '<sup class="g-dagger">\u2020</sup>'
                notation = self.sub(p["notation"]) or ""
                out.append(
                    f'<tr id="gloss:{eid}"><td class="g-cell-term"><span class="g-entry" '
                    f'data-gloss="{eid}" tabindex="0">{term}</span></td>'
                    f'<td class="g-cell-notation">'
                    + (f'<span class="g-entry" data-gloss="{eid}">{notation}</span>'
                       if notation else "")
                    + f'</td><td class="g-cell-meaning">{self.sub(p["definition"])}</td>'
                    f'<td class="g-cell-where">{self.where_html(e.get("label"))}</td></tr>')
            out.append("</tbody></table></section>")
        out.append("</div>")
        return "".join(out)


# -- F7: wrapping does not change layout -------------------------------------------------------

def f7_page(pairs: list[tuple[str, str, str]], katex_css: Path) -> str:
    """A page with each formula typeset without and with its glossary wrappers."""
    rows = "".join(
        f'<div class="pair" data-id="{htmlmod.escape(fid, quote=True)}">'
        f'<div class="a">{a}</div><div class="b">{b}</div></div>' for fid, a, b in pairs)
    return ("<!doctype html><html><head><meta charset=\"utf-8\">"
            f'<link rel="stylesheet" href="{katex_css.as_uri()}">'
            "<style>body{font-size:18px;margin:0}.pair>div{white-space:nowrap;width:max-content}"
            ".katex-display{display:inline-block;margin:0}.katex-display>.katex{display:inline-block}"
            "</style></head><body>" + rows + "</body></html>")


class F7Unavailable(Exception):
    pass


def check_f7(pairs: list[tuple[str, str, str, str]], workdir: Path, katex_css: Path,
             node_bin: str = "node", tolerance: float = 0.5) -> dict[str, Any]:
    """F7: ``pairs`` are (formula id, where, html without wrappers, html with wrappers). Every
    top-level box of each formula must keep its width within ``tolerance`` pixels."""
    reader_dir = Path(__file__).resolve().parent.parent
    if not (reader_dir / "node_modules" / "playwright" / "package.json").exists():
        raise F7Unavailable("playwright is not installed (npm ci in reader/)")
    import subprocess
    workdir.mkdir(parents=True, exist_ok=True)
    page = workdir / "f7.html"
    out = workdir / "f7.json"
    page.write_text(f7_page([(fid, a, b) for fid, _, a, b in pairs], katex_css))
    r = subprocess.run([node_bin, str(reader_dir / "js" / "measure_widths.mjs"), str(page),
                        str(out)], capture_output=True, text=True, cwd=reader_dir)
    if r.returncode != 0:
        raise F7Unavailable(f"measure_widths.mjs failed: {r.stderr.strip()[-600:]}")
    where = {fid: w for fid, w, _, _ in pairs}
    worst = 0.0
    worst_h = 0.0
    over = []
    for res in json.loads(out.read_text())["results"]:
        a, b = res["a"], res["b"]
        if len(a) != len(b) or not a:
            d = float("inf")
        else:
            d = max(abs(x - y) for x, y in zip(a, b))
        worst = max(worst, d)
        worst_h = max(worst_h, abs(res["ha"] - res["hb"]))
        if d > tolerance:
            over.append({"formula": res["id"], "where": where.get(res["id"]),
                         "widths_without": [round(x, 2) for x in a],
                         "widths_with": [round(x, 2) for x in b]})
    return {"formulas": len(pairs), "max_width_diff_px": round(worst, 3),
            "max_height_diff_px": round(worst_h, 3), "tolerance_px": tolerance, "over": over}
