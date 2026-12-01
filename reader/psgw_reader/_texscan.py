"""Small, offset-preserving LaTeX scanning helpers for the figure, table and citation stages.

These are deliberately minimal: they find environments, balanced braces and top-level separators
in text that has already been written in the document's policed subset of LaTeX. They do not
interpret macros. The document converter (``psgw_reader.tex``) has its own, fuller lexer; this
module exists so that the stages here run on their own and never change character offsets.
"""

from __future__ import annotations

import re
from typing import Iterator, NamedTuple


class TexScanError(ValueError):
    """The text is not shaped the way a stage needs (unbalanced braces, missing \\end, ...)."""


def blank_comments(text: str) -> str:
    """Replace every ``%`` comment (up to, not including, the newline) with spaces.

    The result has the same length as ``text`` so offsets into it are offsets into the source.
    A ``%`` preceded by an odd number of backslashes is an escaped percent sign and is kept.
    """
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            out.append(text[i : i + 2])
            i += 2
            continue
        if c == "%":
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


def match_brace(text: str, i: int) -> int:
    """Index of the ``}`` that closes the ``{`` at ``text[i]``."""
    if i >= len(text) or text[i] != "{":
        raise TexScanError(f"expected '{{' at offset {i}")
    depth = 0
    j, n = i, len(text)
    while j < n:
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return j
        j += 1
    raise TexScanError(f"unbalanced '{{' opened at offset {i}")


def skip_space(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def read_group(text: str, i: int) -> tuple[str, int]:
    """Read ``{...}`` at ``i`` (after optional whitespace); return (contents, index after ``}``)."""
    i = skip_space(text, i)
    j = match_brace(text, i)
    return text[i + 1 : j], j + 1


def read_optional(text: str, i: int) -> tuple[str | None, int]:
    """Read ``[...]`` at ``i`` if present (brace-aware); return (contents or None, next index)."""
    k = skip_space(text, i)
    if k >= len(text) or text[k] != "[":
        return None, i
    depth, j = 0, k
    while j < len(text):
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            j = match_brace(text, j) + 1
            continue
        if c == "]":
            return text[k + 1 : j], j + 1
        j += 1
    raise TexScanError(f"unterminated '[' at offset {k}")


class Env(NamedTuple):
    name: str
    start: int  # offset of the backslash of \begin
    body_start: int  # first character after the \begin{name} (and any optional/mandatory args NOT consumed)
    body_end: int  # offset of the backslash of the matching \end
    end: int  # offset after \end{name}


_BEGIN_END = re.compile(r"\\(begin|end)\{([^{}]+)\}")


def iter_envs(text: str, *names: str, start: int = 0, end: int | None = None) -> Iterator[Env]:
    """Yield the outermost ``names`` environments in ``text[start:end]``, in order.

    Nested environments of the same name are matched correctly. An environment nested inside a
    yielded one (of any name in ``names``) is not yielded separately.
    """
    stop = len(text) if end is None else end
    wanted = set(names)
    pos = start
    while True:
        m = _BEGIN_END.search(text, pos, stop)
        if m is None:
            return
        if m.group(1) == "end" or m.group(2) not in wanted:
            pos = m.end()
            continue
        name = m.group(2)
        depth, k = 1, m.end()
        while depth:
            m2 = _BEGIN_END.search(text, k, stop)
            if m2 is None:
                raise TexScanError(f"\\begin{{{name}}} at offset {m.start()} has no matching \\end")
            if m2.group(2) == name:
                depth += 1 if m2.group(1) == "begin" else -1
            k = m2.end()
        yield Env(name, m.start(), m.end(), m2.start(), m2.end())
        pos = m2.end()


def split_top_level(body: str, base: int = 0) -> list[tuple[str, int, int, str]]:
    """Split a tabular body into pieces at top-level ``&`` and ``\\\\``.

    Returns a list of ``(separator, start, end, text)`` where ``separator`` is the token that
    ENDS the piece (``'&'``, ``'\\\\'`` or ``''`` for the last piece) and ``start`` and ``end``
    are offsets (shifted by ``base``) of the piece's text. A top-level separator is one outside
    every brace group and every ``\\begin ... \\end`` pair. A ``\\\\[len]`` row-spacing argument
    is consumed with the separator. ``$...$`` math is not tracked: the document's tables use
    ``&`` and ``\\\\`` inside math only within ``aligned``-style environments, which the
    environment depth already covers.
    """
    pieces: list[tuple[str, int, int, str]] = []
    depth_env = 0
    i, last, n = 0, 0, len(body)
    while i < n:
        c = body[i]
        if c == "\\":
            m = _BEGIN_END.match(body, i)
            if m:
                depth_env += 1 if m.group(1) == "begin" else -1
                i = m.end()
                continue
            if i + 1 < n and body[i + 1] == "\\":
                if depth_env == 0:
                    pieces.append(("\\\\", base + last, base + i, body[last:i]))
                    j = i + 2
                    if j < n and body[j] == "*":
                        j += 1
                    # Like LaTeX, take a following [len] as the row-spacing argument.
                    _, j = read_optional(body, j)
                    i = last = j
                    continue
                i += 2
                continue
            i += 2
            continue
        if c == "{":
            i = match_brace(body, i) + 1
            continue
        if c == "&" and depth_env == 0:
            pieces.append(("&", base + last, base + i, body[last:i]))
            i = last = i + 1
            continue
        i += 1
    pieces.append(("", base + last, base + n, body[last:n]))
    return pieces
