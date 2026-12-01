# psgw web reader

A static website generated from a writeup's `.tex`. It shows the document as written and adds
previews, glossary cards and verification cards beside it. The design is
`docs/architecture/reader_design.md` in popstatgensim. This folder holds the build. The `.tex`
is never edited.

## Commands

Set up once, in this folder: `npm ci`, which installs the pinned `katex`. You also need Python
with PyYAML and Jinja2 (`source ~/alkes_nuno/.venv_py13/bin/activate`).

```
make doctor     # which tools are present and which stages can run
make check      # strict conversion and fidelity checks F1-F5; writes no site
make build      # the site, into $(OUT)
make serve      # python -m http.server on $(OUT), for VS Code's port forwarding
make test       # the unit tests (synthetic fixtures; real-document tests skip if it is absent)
```

To view the site, open `$(OUT)/index.html` from disk, or run `make serve` and forward the
port. `DOC` selects the `.tex`. The default is `relative_covariance.tex`. `OUT` defaults to
`/n/scratch/users/<u>/<user>/psgw_reader/<name>/`. Each target calls
`python -m psgw_reader {doctor,build,check} [--doc PATH] [--out DIR] [--fresh]`, where
`--fresh` reruns LaTeX even when its cached run is current. Exit codes:

- `0` when all checks pass and, for `build`, the site is written.
- `1` when a fidelity check fails. No site is written in that case.
- `2` when a tool is missing or fails.

The output folder contains:

- `index.html`.
- `assets/`: KaTeX's CSS and fonts, plus the interface's CSS and scripts. Without
  `static/reader.css`, it uses the converter's minimal stylesheet.
- `figures/*.svg`.
- `document.json`: the tree described below.
- `build.json`: input digests, check results, warnings, counts, and the source ranges not shown.
- `.cache/`: LaTeX runs and figures, cached by the digest of their inputs.

## Stages

1. **LaTeX** (`latex.py`). Runs `pdflatex`, `bibtex`, `pdflatex`, `pdflatex` in
   `.cache/latex/<digest>/`. The `.aux` gives LaTeX's own numbers and citation numbers, and the
   `.bbl` gives the reference list. The repository's PDF and working tree are not touched.
   bibtex cannot open a `\bibdata` path that starts with `../`, so after the first pass the
   build rewrites that path in the `.aux` to an absolute one.
2. **Convert** (`tex/`). `lexer.py` splits the source into tokens that cover it exactly.
   `parser.py` is the strict converter. `numbering.py` holds LaTeX's counters, `mathsrc.py` reads
   rows and labels in displays, and `resolve.py` resolves references.
3. **Figures** (`figures.py`). Each TikZ picture is compiled alone to SVG.
4. **Math** (`mathrender.py`, `js/render_math.mjs`). KaTeX runs at build time.
5. **Emit** (`emit.py`, `templates/`). The page follows the page contract (design 5.6). Tables
   go through `tables.py` and citations and the reference list through `bib.py`.

## Fidelity checks

`build` and `check` both run F1 to F5. A failure stops the build before any site is written.

| id | what is checked |
|---|---|
| F1 | Every token of the source is claimed exactly once, by a node in the tree, or as a comment, a `\toagent` note or the preamble. The report lists the ranges not shown in the page by category: `comment`, `toagent`, `preamble`, and `layout` (commands with no web meaning, such as `\clearpage` and `\setlength`). |
| F2 | The converter knows every command and environment. An unknown one stops the build and names its line. |
| F3 | Every label's number equals the `.aux`, in both directions. |
| F4 | Every `\ref`, `\eqref`, `\assumptionid`, `\approximationid` and citation resolves, including those inside formulas. `\approximationid` on an assumption box fails, because its link dangles in the PDF too. |
| F5 | Every formula typesets in KaTeX, with errors thrown and strict mode on. The only exception is KaTeX's HTML extension, which the build uses for tags and links. |

F6 to F8 belong to later tasks: the verification layer, the glossary layer, and the contact
sheets.

## What the converter handles

The converter handles the constructs in the table of design section 4.2. Anything else stops
the build with a line number. To support a new construct, add it to the tables at the top of
`tex/parser.py` and add a test to `tests/test_converter.py`.

- **Layout commands.** `\clearpage`, `\vspace`, `\setlength`, `\centering`, `\begingroup` and
  `\endgroup` are claimed as `layout`. Size switches before a table set the table's size. Inside
  running text, a size switch becomes a `size` node that runs to the end of its group.
- **Macros the document defines.** A macro made with `\newcommand` in the body, such as
  `\twoline`, is expanded. A sub-parser converts the expansion. The invocation keeps its source
  range, and the expansion has none.
- **Math.** Math is passed to KaTeX as written. The macros come from `macros.sty`, `config.sty`
  and the body, plus a fixed table in `mathrender.py`. That table maps `\add`, `\remove` and
  `\adds` to classes, so that the page's switches and themes can restyle them.
- **Equation numbers.** The converter writes them as explicit `\tag*` on each row. KaTeX's
  counters are never used. A multi-row `align` is typeset as `align*` with one tag per numbered
  row, and KaTeX sets each tag level with its row.
- **The generated glossary.** `\input{glossary.tex}` becomes a `glossary` node, a hook for the
  glossary layer. The converter does not parse generated LaTeX.

## The tree (`document.json`)

Every node has a `type` and `src: [start, end)`, the character offsets in the `.tex`. A node
produced by expanding a document macro has `src: null`. A node may also have `children`. Some
attributes hold node lists, for example `title`, `caption`, `name`, `related` and
`justification`.

| type | attributes | children |
|---|---|---|
| `document` | `title`, `date` | blocks and sections |
| `title` | `title`, `date`, `date_text` (from `\maketitle`) | none |
| `section` | `level` (1 for `\section` up to 4 for `\paragraph`), `number` (null when unnumbered), `label`, `labels`, `appendix`, `title` | the blocks of the section |
| `paragraph` | `role: "makebox"` for a `\makebox` line, with `width` and `pos` | inline nodes, `display`, `subequations`, `parbreak` |
| `display` | `env` (`equation`, `equation*`, `align`, `align*`, or `displaymath` for `$$`), `tex`, `rows` (each with `tex`, `sep`, `number`, `labels`), `number` and `label` (single-number displays), `multiline`, `group` (the enclosing `subequations` number), `refs` (references inside the formula, resolved: `href`, `ref_type`, `text`) | none |
| `subequations` | `number`, `label` | like a paragraph's children; its displays are lettered |
| `math` (inline) | `tex`, `refs` | none |
| `box` | `kind` (`assumption` or `approximation`), `id`, `name`, `related`, `justification`, `bundles` | blocks |
| `list` | `ordered`, `options` | `item` nodes, each with `mark` and block children |
| `float` | `kind` (`figure` or `table`), `sideways`, `placement`, `floatcard`, `number`, `label`, `caption` | blocks: `figure_body`, `table`, `paragraph` |
| `figure_body` | `source` (`file` or `inline`), `path` or `tikz`, `resize` | none |
| `table` | `env`, `pos`, `spec`, `columns` (`align`, `width`, `rule_left`, `rule_right`, `pre`), `head_rows`, `size`, `arraystretch`, `tabcolsep_pt` | `row` nodes (`rule_above`, `rule_below`, `spacing`) of `cell` nodes |
| `text` | `text` (ligatures applied: dashes, quotes, ties) | none |
| `emph`, `strong`, `code`, `sup`, `size` (`size`), `adds` | none | inline nodes |
| `ref` | `cmd`, `target`, and after resolution `href`, `ref_type` (`section`, `equation`, `figure`, `table`, `box`), `text` | none |
| `cite` | `cmd`, `options`, `keys`, `entries` | none |
| `note` | `kind` (`todo`, `question` or `toself`; `\unsure` maps to `question` and `\comment` to `toself`), `cmd` | inline nodes |
| `revision` | `kind` (`add` or `remove`), `block` (true for the `added` and `removed` environments) | inline nodes, or blocks when `block` is true |
| `macro` | `name` | the expansion |
| `linebreak`, `parbreak`, `anchor` (`name`), `glossary` (`path`), `bibliography` (`file`) | | |

In LaTeX, a paragraph can contain a display, and the sentence after the display continues the
paragraph. The emitter therefore writes a paragraph as alternating `<p>` blocks and display
blocks. Text that follows a display is written as `<p class="cont">`.

## Tests

`tests/fixtures/synthetic.tex` is a synthetic document that uses every construct in the table of
4.2. It finds the real `tex/config.sty` through `\input@path`. The tests never store a copy of a
writeup. The tests that read the real document find it by path and are skipped when it is
absent.

## The interface

`static/` holds the reading interface: `reader.css`, and classic scripts that share one global
object, `window.reader`. They are not modules, so the site opens from disk. The build copies
them into `assets/`. `strings.js` (every phrase the interface says) and `state.js` (data
registry, remembered view choices) load in `<head>`, so the remembered theme applies before the
first paint. The others load at the end of `<body>` in the order of `SCRIPT_ORDER` in
`psgw_reader/build.py`. Each registers on `reader.on('init')`, and `reader.js` emits that event
on `DOMContentLoaded`. A data file (`data/<name>.js`, calling `reader.register(name, value)`)
can therefore be included anywhere after `state.js`. A data file can also be loaded later with
`reader.load(name)`.

The interface reads only the attributes of the page contract (design 5.6), never TeX, and
computes no numbers. Later layers add to a card through `reader.cardSections` (a function called
with `{key, kind, target, body}` after a card is drawn) and add kinds of object to
`reader.kinds`.

It is developed against a hand-made fixture page (`tests/fixture/page.html`, synthetic, with
one of each object of the contract and a small glossary in `glossary.json`). `npm ci` also
installs Playwright for the tests and screenshots. They use the Chromium cached in
`~/.cache/ms-playwright`.

```
make fixture          # typeset the fixture into $(FIXTURE)
make test-interface   # the scripted acceptance run on the fixture, opened from file://; exit 1 on a failure
make shots            # screenshots at 1600, 1200 and 800 px, light and dark; SHOTS_OF=<site> for another build
```

`shots/shots.mjs SITE OUT [--section ID]` writes the screenshots to OUT (default
`/n/scratch/users/<u>/<user>/psgw_reader/shots/<site name>/`).
