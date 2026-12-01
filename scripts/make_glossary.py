#!/usr/bin/env python3
"""Render a writeup's glossary.yaml into the LaTeX fragment its appendix inputs.

    python scripts/make_glossary.py writeups/.../glossary.yaml            # writes glossary.tex beside it
    python scripts/make_glossary.py writeups/.../glossary.yaml --check    # validate; fail if glossary.tex is stale
    python scripts/make_glossary.py writeups/.../glossary.yaml --json out.json
    python scripts/make_glossary.py writeups/.../glossary.yaml --symbols path/to/symbols.yaml

The schema is documented at the top of each glossary.yaml. Validation always runs: required keys,
unique ids, the index-letter tables (placeholders, literals), known kinds, related ids that exist, labels that exist in the document, and text
fields restricted to the LaTeX subset a web page can render with KaTeX alone. With --symbols, the
`symbols_yaml` ids are checked against that symbol table too.

Needs only PyYAML.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

SCHEMA_VERSION = 1

ENTRY_KEYS = {
    "id", "term", "symbol", "forms", "kind", "definition", "draft", "introduced_as", "domain",
    "label", "related", "aliases", "symbols_yaml", "review",
}
REQUIRED_ENTRY_KEYS = {"id", "kind", "definition"}
INTRODUCED_AS = {"bold", "emphasis"}
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LETTER_RE = re.compile(r"^[A-Za-z]$")
BOX_RE = re.compile(r"^(assumption|approximation)\.([A-Za-z0-9-]+)$")

# Text-mode commands allowed outside $...$ in text fields (see the schema).
TEXT_COMMANDS = {"emph", "assumptionid", "approximationid"}
# Label prefixes and how the "Where" column prints them.
LABEL_PREFIXES = {
    "eq": r"Eq.~\eqref{{{}}}",
    "sec": r"Sec.~\ref{{{}}}",
    "app": r"App.~\ref{{{}}}",
    "fig": r"Fig.~\ref{{{}}}",
    "tab": r"Tab.~\ref{{{}}}",
}

# Column widths of the generated tables; they add up to a little under the text width of an A4
# page with 1in margins once the inner column separations are counted.
COLUMNS = (
    r"@{}>{\raggedright\arraybackslash}p{2.7cm}"
    r" >{\raggedright\arraybackslash}p{3.1cm}"
    r" >{\raggedright\arraybackslash}p{6.3cm}"
    r" >{\raggedright\arraybackslash}p{2.4cm}@{}"
)

DRAFT_NOTE = (
    r"Entries marked $^\dagger$ have definitions drafted for this glossary that the author has "
    r"not yet reviewed."
)


class GlossaryError(Exception):
    pass


def split_math(text: str) -> tuple[list[str], list[str]]:
    """Split text into its parts outside and inside $...$; raise on an unbalanced $."""
    parts = re.split(r"(?<!\\)\$", text)
    if len(parts) % 2 == 0:
        raise GlossaryError("unbalanced $")
    return parts[0::2], parts[1::2]


def check_text(text: str, where: str, errors: list[str]) -> None:
    """Check a text field against the allowed LaTeX subset."""
    if not isinstance(text, str):
        errors.append(f"{where}: must be a string")
        return
    try:
        outside, _ = split_math(text)
    except GlossaryError as err:
        errors.append(f"{where}: {err}")
        return
    for chunk in outside:
        for bad in ("&", "%", "#", "\\\\"):
            if bad in chunk:
                errors.append(f"{where}: '{bad}' is not allowed in text")
        for cmd in re.findall(r"\\([A-Za-z]+|.)", chunk):
            if cmd not in TEXT_COMMANDS:
                errors.append(f"{where}: text command \\{cmd} is not allowed outside $...$")


def document_anchors(tex_path: Path) -> set[str]:
    """Every \\label and assumption/approximation box anchor of the document."""
    tex = tex_path.read_text()
    anchors = set(re.findall(r"\\label\{([^}]+)\}", tex))
    for env, box_id in re.findall(r"\\begin\{(assumption|approximation)\}\{([^}]+)\}", tex):
        anchors.add(f"{env}.{box_id}")
    return anchors


def symbol_ids(symbols_path: Path) -> set[str]:
    data = yaml.safe_load(symbols_path.read_text())
    return {entry["id"] for entry in data.get("symbols", []) if "id" in entry}


def check_index_letters(data: dict, errors: list[str]) -> None:
    """The optional `placeholders` and `literals` tables: single letters, and literal types that
    placeholders define."""
    placeholders = data.get("placeholders")
    literals = data.get("literals")
    types: set[str] = set()
    if placeholders is not None:
        if not isinstance(placeholders, dict):
            errors.append("placeholders: must be a map from a letter to a type")
        else:
            for letter, kind in placeholders.items():
                if not (isinstance(letter, str) and LETTER_RE.match(letter)):
                    errors.append(f"placeholders: {letter!r} is not a single letter")
                if not (isinstance(kind, str) and kind):
                    errors.append(f"placeholders.{letter}: the type must be a word")
                else:
                    types.add(kind)
    if literals is not None:
        if not isinstance(literals, dict):
            errors.append("literals: must be a map from a type to a list of letters")
            return
        for kind, letters in literals.items():
            if kind not in types:
                errors.append(f"literals.{kind}: not a type in placeholders")
            if not isinstance(letters, list):
                errors.append(f"literals.{kind}: must be a list of letters")
                continue
            for letter in letters:
                if not (isinstance(letter, str) and LETTER_RE.match(letter)):
                    errors.append(f"literals.{kind}: {letter!r} is not a single letter")


def validate(data: dict, glossary_path: Path, symbols_path: Path | None) -> list[str]:
    errors: list[str] = []
    if data.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    document = data.get("document") or {}
    for key in ("id", "title", "source"):
        if not document.get(key):
            errors.append(f"document.{key} is required")
    if "intro" in document:
        check_text(document["intro"], "document.intro", errors)

    check_index_letters(data, errors)

    kinds = data.get("kinds") or []
    kind_ids = [kind.get("id") for kind in kinds]
    if len(set(kind_ids)) != len(kind_ids):
        errors.append("kinds: duplicate id")
    for kind in kinds:
        if not kind.get("id") or not kind.get("title"):
            errors.append(f"kinds: {kind!r} needs an id and a title")

    entries = data.get("entries") or []
    seen: set[str] = set()
    for entry in entries:
        if "id" not in entry:
            errors.append(f"entry without an id: {entry!r}")
            continue
        eid = entry["id"]
        where = f"entry {eid}"
        if not ID_RE.match(str(eid)):
            errors.append(f"{where}: id must be lowercase kebab-case")
        if eid in seen:
            errors.append(f"{where}: duplicate id")
        seen.add(eid)
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        missing = REQUIRED_ENTRY_KEYS - set(entry)
        if missing:
            errors.append(f"{where}: missing keys {sorted(missing)}")
        if not entry.get("term") and not entry.get("symbol"):
            errors.append(f"{where}: needs a term or a symbol")
        if entry.get("kind") not in kind_ids:
            errors.append(f"{where}: unknown kind {entry.get('kind')!r}")
        for key in ("term", "definition"):
            if key in entry:
                check_text(entry[key], f"{where}.{key}", errors)
        for alias in entry.get("aliases") or []:
            check_text(alias, f"{where}.aliases", errors)
        for key in ("symbol", "domain"):
            if key in entry and not isinstance(entry[key], str):
                errors.append(f"{where}.{key}: must be a string")
        if "symbol" in entry and "$" in entry["symbol"]:
            errors.append(f"{where}.symbol: write it without $ delimiters")
        for key in ("forms", "related", "aliases", "symbols_yaml"):
            if key in entry and not isinstance(entry[key], list):
                errors.append(f"{where}.{key}: must be a list")
        if "draft" in entry and not isinstance(entry["draft"], bool):
            errors.append(f"{where}.draft: must be true or false")
        if "introduced_as" in entry and entry["introduced_as"] not in INTRODUCED_AS:
            errors.append(f"{where}.introduced_as: must be one of {sorted(INTRODUCED_AS)}")

    for entry in entries:
        for rel in entry.get("related") or []:
            if ":" not in rel and rel not in seen:
                errors.append(f"entry {entry.get('id')}: related id {rel!r} does not exist")

    source = glossary_path.parent / document.get("source", "")
    if document.get("source") and source.is_file():
        anchors = document_anchors(source)
        for entry in entries:
            label = entry.get("label")
            if label and label not in anchors:
                errors.append(f"entry {entry.get('id')}: label {label!r} is not in {source.name}")
            if label and not BOX_RE.match(label) and label.split(":", 1)[0] not in LABEL_PREFIXES:
                errors.append(f"entry {entry.get('id')}: label prefix of {label!r} is not printable")
    elif document.get("source"):
        errors.append(f"document.source {source} does not exist")

    if symbols_path is not None:
        known = symbol_ids(symbols_path)
        for entry in entries:
            for sid in entry.get("symbols_yaml") or []:
                if sid not in known:
                    errors.append(f"entry {entry.get('id')}: symbols_yaml id {sid!r} is not in {symbols_path}")
    return errors


def where_cell(label: str | None) -> str:
    if not label:
        return ""
    box = BOX_RE.match(label)
    if box:
        return rf"\{box.group(1)}id{{{box.group(2)}}}"
    prefix = label.split(":", 1)[0]
    return LABEL_PREFIXES[prefix].format(label)


def term_cell(entry: dict) -> str:
    # \leavevmode: a \hypertarget in vertical mode would push the cell's text down a line.
    cell = rf"\leavevmode\hypertarget{{gloss:{entry['id']}}}{{}}"
    term = entry.get("term")
    if term:
        style = entry.get("introduced_as")
        if style == "bold":
            term = rf"\textbf{{{term}}}"
        elif style == "emphasis":
            term = rf"\emph{{{term}}}"
        cell += term
    if entry.get("draft"):
        cell += r"$^\dagger$"
    return cell


def notation_cell(entry: dict) -> str:
    symbol = entry.get("symbol")
    if not symbol:
        return ""
    if entry.get("domain"):
        return f"${symbol} \\in {entry['domain']}$"
    return f"${symbol}$"


def render(data: dict, yaml_name: str) -> str:
    document = data["document"]
    entries = data["entries"]
    lines = [
        f"% Generated by scripts/make_glossary.py from {yaml_name}. Do not edit this file;",
        f"% edit {yaml_name} and rerun the script (or `make`).",
        "",
    ]
    if document.get("intro"):
        lines += [" ".join(document["intro"].split()), ""]
    if any(entry.get("draft") for entry in entries):
        lines += [DRAFT_NOTE, ""]
    for kind in data["kinds"]:
        rows = [entry for entry in entries if entry["kind"] == kind["id"]]
        if not rows:
            continue
        lines += [
            rf"\paragraph{{{kind['title']}}}",
            r"\begingroup",
            r"\footnotesize",
            r"\setlength{\tabcolsep}{4pt}",
            r"\renewcommand{\arraystretch}{1.15}",
            rf"\begin{{longtable}}{{{COLUMNS}}}",
            r"    \textbf{Term} & \textbf{Notation} & \textbf{Meaning} & \textbf{Where} \\",
            r"    \hline",
            r"    \endhead",
        ]
        for entry in rows:
            definition = " ".join(entry["definition"].split())
            cells = [term_cell(entry), notation_cell(entry), definition, where_cell(entry.get("label"))]
            lines.append("    " + " & ".join(cells) + r" \\")
        lines += [r"\end{longtable}", r"\endgroup", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("glossary", type=Path, help="the glossary.yaml to render")
    parser.add_argument("-o", "--output", type=Path, help="LaTeX output (default: glossary.tex beside the YAML)")
    parser.add_argument("--check", action="store_true", help="write nothing; fail if invalid or if the output is stale")
    parser.add_argument("--json", type=Path, help="also write the glossary as JSON to this path")
    parser.add_argument("--symbols", type=Path, help="a symbols.yaml to check the symbols_yaml ids against")
    args = parser.parse_args(argv)

    data = yaml.safe_load(args.glossary.read_text())
    errors = validate(data, args.glossary, args.symbols)
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    output = args.output or args.glossary.with_suffix(".tex")
    tex = render(data, args.glossary.name)
    if args.check:
        if not output.is_file() or output.read_text() != tex:
            print(f"{output} is out of date with {args.glossary}", file=sys.stderr)
            return 1
        print(f"{args.glossary}: valid, {len(data['entries'])} entries; {output.name} is up to date")
        return 0

    output.write_text(tex)
    if args.json:
        args.json.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    drafts = sum(1 for entry in data["entries"] if entry.get("draft"))
    print(f"{output}: {len(data['entries'])} entries ({drafts} draft)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
