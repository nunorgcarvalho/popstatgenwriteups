"""Split LaTeX source into tokens that tile it exactly.

Every character of the source belongs to exactly one token, and tokens are in source order, so a
converter that assigns every token to a node covers the source (fidelity check F1).
"""

from __future__ import annotations

from dataclasses import dataclass

# Characters that end a run of plain text.
_SPECIAL = set("\\{}[]$%~&^_#")
_SPACE = set(" \t\r\n")


@dataclass(slots=True)
class Token:
    """One token: ``kind``, its half-open character range ``[start, end)``, and its value.

    Kinds: ``cs`` (a control sequence; ``value`` is its name without the backslash), ``bgroup``,
    ``egroup``, ``lbrack``, ``rbrack``, ``math`` (``$``), ``dmath`` (``$$``), ``comment``
    (``%`` to the end of the line, newline excluded), ``space`` (white space with at most one
    newline), ``par`` (white space containing a blank line), ``tilde``, ``amp``, ``sup``,
    ``sub``, ``hash`` and ``text`` (a run of anything else).
    """

    kind: str
    start: int
    end: int
    value: str


_SINGLE = {"{": "bgroup", "}": "egroup", "[": "lbrack", "]": "rbrack", "~": "tilde",
           "&": "amp", "^": "sup", "_": "sub", "#": "hash"}


def _is_letter(c: str) -> bool:
    return ("a" <= c <= "z") or ("A" <= c <= "Z")


def lex(src: str, start: int = 0, end: int | None = None) -> list[Token]:
    """Tokens of ``src[start:end]``, with offsets into ``src``."""
    n = len(src) if end is None else end
    i = start
    out: list[Token] = []
    while i < n:
        c = src[i]
        if c == "\\":
            if i + 1 >= n:
                out.append(Token("text", i, i + 1, "\\"))
                i += 1
            elif _is_letter(src[i + 1]):
                j = i + 1
                while j < n and _is_letter(src[j]):
                    j += 1
                out.append(Token("cs", i, j, src[i + 1:j]))
                i = j
            else:
                out.append(Token("cs", i, i + 2, src[i + 1]))
                i += 2
        elif c == "%":
            j = src.find("\n", i)
            j = n if j < 0 or j > n else j
            out.append(Token("comment", i, j, src[i:j]))
            i = j
        elif c == "$":
            if i + 1 < n and src[i + 1] == "$":
                out.append(Token("dmath", i, i + 2, "$$"))
                i += 2
            else:
                out.append(Token("math", i, i + 1, "$"))
                i += 1
        elif c in _SINGLE:
            out.append(Token(_SINGLE[c], i, i + 1, c))
            i += 1
        elif c in _SPACE:
            j = i
            while j < n and src[j] in _SPACE:
                j += 1
            ws = src[i:j]
            out.append(Token("par" if _has_blank_line(ws) else "space", i, j, ws))
            i = j
        else:
            j = i
            while j < n and src[j] not in _SPECIAL and src[j] not in _SPACE:
                j += 1
            out.append(Token("text", i, j, src[i:j]))
            i = j
    return out


def _has_blank_line(ws: str) -> bool:
    """True when white space contains an empty line (two newlines with only blanks between)."""
    return ws.count("\n") >= 2


def line_of(src: str, offset: int) -> int:
    """1-based line number of a character offset."""
    return src.count("\n", 0, offset) + 1
