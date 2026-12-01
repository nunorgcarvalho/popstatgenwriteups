"""The converter's tree: nodes that know which characters of the source they came from.

A node has a ``type``, a source range ``src = [start, end)`` (character offsets into the
``.tex``; ``None`` for content produced by expanding a macro defined in the document), its
``children`` and type-specific attributes. Attributes whose value is a list of nodes (a section
title, a caption, a box's name or ``related`` note) are trees too. ``document.json`` is
``Node.to_json()`` of the root; ``reader/README.md`` describes every type.
"""

from __future__ import annotations

from typing import Any, Iterator


class Node:
    __slots__ = ("type", "src", "attrs", "children", "nid")

    _next_id = 0

    def __init__(self, type: str, children: list["Node"] | None = None, **attrs: Any) -> None:
        self.type = type
        self.src: list[int] | None = None
        self.attrs: dict[str, Any] = attrs
        self.children: list[Node] = children if children is not None else []
        Node._next_id += 1
        self.nid = Node._next_id

    def __getitem__(self, key: str) -> Any:
        return self.attrs[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.attrs[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.attrs.get(key, default)

    def __repr__(self) -> str:
        return f"Node({self.type!r}, src={self.src}, {len(self.children)} children)"

    # -- traversal -------------------------------------------------------------------------

    def subtrees(self) -> Iterator["Node"]:
        """The node lists hanging off attributes (titles, captions, box parts)."""
        for v in self.attrs.values():
            if isinstance(v, list) and v and isinstance(v[0], Node):
                yield from v
            elif isinstance(v, Node):
                yield v

    def walk(self) -> Iterator["Node"]:
        """This node and every node below it, children and attribute trees, in document order
        of attributes first (a heading's title before its body)."""
        yield self
        for n in self.subtrees():
            yield from n.walk()
        for c in self.children:
            yield from c.walk()

    # -- serialization ---------------------------------------------------------------------

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"type": self.type, "src": self.src}
        for k, v in self.attrs.items():
            if k.startswith("_"):
                continue
            out[k] = _jsonable(v)
        if self.children:
            out["children"] = [c.to_json() for c in self.children]
        return out


def _jsonable(v: Any) -> Any:
    if isinstance(v, Node):
        return v.to_json()
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    return v


def plain_text(nodes: list[Node]) -> str:
    """The text of an inline node list, without markup (for titles in data attributes)."""
    out: list[str] = []
    for n in nodes:
        if n.type == "text":
            out.append(n["text"])
        elif n.type == "math":
            out.append("$" + n["tex"] + "$")
        elif n.type == "ref":
            out.append(n.get("text") or "")
        else:
            out.append(plain_text(n.children))
    return "".join(out)
