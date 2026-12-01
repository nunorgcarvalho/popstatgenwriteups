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
make check      # strict conversion and fidelity checks F1-F5 and F7; writes no site
make build      # the site, into $(OUT)
make serve      # serve $(OUT) on 127.0.0.1:$(PORT), compressed, for VS Code's port forwarding
make test       # the unit tests (synthetic fixtures; real-document tests skip if it is absent)
make contact    # F8: contact sheets of the numbered displays, PDF beside reader, into $(F8)
```

`BUNDLE=PATH` gives `build` and `check` a verification bundle (see "The verification layer"
below); `python -m psgw_reader` takes it as `--bundle PATH`.

To view the site, open `$(OUT)/index.html` from disk, or run `make serve` and forward the
port. `make serve` runs `python -m psgw_reader serve SITE --port N` (`psgw_reader/serve.py`,
standard library only, also runnable on its own as `python3 serve.py SITE PORT`): it listens on
127.0.0.1 only, so other users of a shared node cannot reach it, and sends text files
gzip-compressed (the page is about 4 MB as HTML, a quarter of a megabyte compressed). In VS
Code, forward the port in the Ports view and open `http://localhost:PORT/`. The folder is
self-contained (the verification report is copied in as `report/index.html`), so it can also be
packed and opened anywhere. `DOC` selects the `.tex`. The default is `relative_covariance.tex`. `OUT` defaults to
`/n/scratch/users/<u>/<user>/psgw_reader/<name>/`. Each target calls
`python -m psgw_reader {doctor,build,check} [--doc PATH] [--out DIR] [--fresh] [--glossary YAML]`,
where `--fresh` reruns LaTeX even when its cached run is current and `--glossary` names the
glossary (default: the `glossary.yaml` beside the `.tex`, if there is one). Exit codes:

- `0` when all checks pass and, for `build`, the site is written.
- `1` when a fidelity check fails. A build writes no site when F1 to F5 fail; when only F7
  fails, it writes the site and warns, and `check` exits 1.
- `2` when a tool is missing or fails.

The output folder contains:

- `index.html`.
- `assets/`: KaTeX's CSS and fonts, plus the interface's CSS and scripts. Without
  `static/reader.css`, it uses the converter's minimal stylesheet.
- `figures/*.svg`.
- `data/glossary.js`: the glossary cards' data (see "The glossary layer").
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
| F6 | With a bundle whose document digest equals this document's: every item is placed by its own anchor, its place is in the page, the section it is found in has the number the plan recorded (the title, for a `\paragraph`), and positions never decrease along the plan's `order`. With a bundle of another version, F6 is "not run" and what cannot be placed is listed as warnings. |

| F7 | Wrapping the glossary's symbols leaves each formula's layout unchanged: every formula with a wrapped symbol is typeset again without the wrappers, and the width of each of KaTeX's top-level boxes must agree within half a pixel, measured in headless Chromium (`js/measure_widths.mjs`). It runs when a glossary is loaded and Playwright is installed; otherwise it is reported as not run. |

F8 is a review aid rather than a pass/fail check: `make contact` (`shots/contact_pdf.py`, then
`shots/contact.mjs`) rasterizes the cached PDF at 108 dpi (its 12 pt text as large as the
reader's 18 px), finds each display's number with `pdftotext -bbox-layout` (a number alone on its
line, in the right margin), and writes one sheet per section part to `$(F8)/sheets/`: each
numbered display of the reader (1600 px, light) beside the PDF crop around the same number. A
person compares them; the review of the critique build is in `CRITIQUE_GUIDE.md`.

## Layout details worth knowing

- **Punctuation next to inline math.** A browser may break a line between a formula and the
  comma after it, or after an opening bracket before it; TeX never does. The emitter wraps a
  short formula (at most two of KaTeX's breakable pieces) with that punctuation in
  `<span class="mglue">` (no wrapping inside); a longer formula keeps its own break points. The
  glossary layer does the same with `.g-nobr`.
- **Table columns.** A `p{w}` column is written as a share of the text width (`<col
  style="width:X%;--tw:X">`). In the article, which is a CSS size container, its width is
  `X cqw`, that share of the text width as in LaTeX, so that `l` and `c` columns keep their
  natural width.
- **Narrow windows.** Below 1200 px the cards are a drawer; below 900 px the outline is a button
  (the design says about 800; at 800 px the outline left the article too narrow).
- **Markers and wide displays.** A display that carries a status marker extends into the gutter
  only up to the marker's room, and its marker then moves to the gutter's outer edge, so that no
  marker covers an equation number.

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
- **The generated glossary.** `\input{glossary.tex}` becomes a `glossary` node. The converter
  does not parse generated LaTeX: the glossary layer renders the appendix tables from
  `glossary.yaml` itself.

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
| `text` | `text` (ligatures applied: dashes, quotes, ties); `terms`, added by the glossary layer: `[start, end, entry id]` for each term marked in the text | none |
| `emph`, `strong`, `code`, `sup`, `size` (`size`), `adds` | `gloss_home` on the `emph` or `strong` that introduces a glossary term (added by the glossary layer) | inline nodes |
| `ref` | `cmd`, `target`, and after resolution `href`, `ref_type` (`section`, `equation`, `figure`, `table`, `box`), `text` | none |
| `cite` | `cmd`, `options`, `keys`, `entries` | none |
| `note` | `kind` (`todo`, `question` or `toself`; `\unsure` maps to `question` and `\comment` to `toself`), `cmd` | inline nodes |
| `revision` | `kind` (`add` or `remove`), `block` (true for the `added` and `removed` environments) | inline nodes, or blocks when `block` is true |
| `macro` | `name` | the expansion |
| `linebreak`, `parbreak`, `anchor` (`name`), `glossary` (`path`), `bibliography` (`file`) | | |

In LaTeX, a paragraph can contain a display, and the sentence after the display continues the
paragraph. The emitter therefore writes a paragraph as alternating `<p>` blocks and display
blocks. Text that follows a display is written as `<p class="cont">`.

## The glossary layer

`psgw_reader/glossary.py` (design section 6). The glossary is the `glossary.yaml` beside the
document; its schema is documented in the file's header and checked by
`scripts/make_glossary.py`, whose validation the reader runs too.

- **Symbols in formulas.** Every formula is read as atoms: a base (a letter, a Greek letter, a
  font or accent group such as `\mathbf{e}` or `\widehat{f}`, or a document macro that stands
  for one) with its scripts, and an argument list where some entry is written in function
  notation (`m(i)`, `\Mu(i,j)`). Macros are expanded before comparing, so `\VAt` and
  `V_A^{(t)}` are one symbol. Each atom is compared whole with every entry's `symbol` and
  `forms`. The index letters of the YAML's `placeholders` table stand for any index of their
  type: a placeholder letter or a `literals` letter of that type, with primes (`k'`); for an
  individual also a parent (`m(i)`, `u(j)`); for a generation also `t+1`, `t_i`,
  `\hat{t}_{ij}` or a number. A template with an argument list needs the document to have one;
  a template without one matches either way. A symbol with a numeric power (`\beta_k^2`) or a
  transpose that matches no template is tried without it. The most specific template wins
  (literal parts count twice a placeholder; a repeated placeholder and an argument list each
  add one). When two entries match equally, the symbol is left alone and reported. Bare index
  letters inside scripts (`\sum_k`) are not wrapped.
- **Wrapping.** A matched symbol, scripts included (for a function only its head), becomes
  `{\mathord{\htmlData{gloss=<id>}{...}}}` before KaTeX runs. Its HTML is a span with
  `data-gloss`, the trigger of the interface's glossary previews and cards. The `\mathord`
  keeps the space KaTeX puts after the symbol outside that span. F7 checks that layout does not
  change.
- **Terms in prose.** An entry whose `introduced_as` is `bold` (`emphasis`) has its home at
  the first bold (italic) span whose text is its term or an alias: `<span class="term home"
  data-gloss>` around the author's own markup. Other occurrences in running text, not in
  headings, box names, formulas or the author's notes, are matched by term and aliases (the
  longest first), ignoring case, allowing a plural ending and treating hyphens and spaces
  alike, and become `<span class="term" data-gloss>`. The interface underlines the first in
  each section.
- **Notation conventions.** Entries of the `convention` kind give a notation rule by example
  (a hat, a bold face). Their examples are other entries' symbols, so they are not matched in
  formulas nor their terms in prose; they have cards and appendix rows like any entry, and
  `build.json` lists them as excluded.
- **The data file.** `data/glossary.js` registers `psgw.reader_glossary/1`: `order`, `kinds`
  and, per entry, `term`, `symbol`, `kind`, `definition`, `domain`, `forms`, `related`, `draft`,
  `home` and `aliases`. Math is typeset at build time. Symbols in definitions are wrapped too,
  so they are live in cards. `home` is the entry's `label` when there is no term home. The page
  includes the file in `<head>` after `state.js`.
- **The appendix.** The `glossary` node is rendered from the YAML as the generated
  `glossary.tex` is: the intro, the draft note, and one table per kind with Term, Notation,
  Meaning and Where. Each row has the id `gloss:<id>`, as the PDF's link target does.
- **The report.** `build.json` → `glossary`: `symbols` (counts; `ambiguous`,
  `resolved_by_specificity`, `matched_without_power`, `unmatched`, `templates_without_match`,
  `entries_without_match`, `not_templates`, `excluded`) and `terms` (homes, `home_missing`,
  occurrences, the most marked entries, words shared by two entries). These are the work list
  for whoever curates the glossary.

`node shots/glossary.mjs SITE [OUT] [--entries id,...]` screenshots, for each entry, the preview
and the pinned card opened from the first symbol or term in the article, and the appendix, in
both themes.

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

## The verification layer

`psgw_reader/verification.py` (build) and `static/verify.js` (interface) add what the
verification system knows about each assumption, result and definition (design 7). The only
input is the bundle `reader.json` (`psgs.reader_bundle/1`, written by psgs `check report`). The
default is `verification/report/reader.json` beside the document; `--bundle` names another.
Without a bundle there is no verification layer and no marker switch.

**Placing items** (stage 5). Each item is placed by its anchor, never by the plan's stored
offsets:

- `box`: the box with that id.
- `label`: the labeled display, line, figure, table or heading.
- `quote`: a search of the source with whitespace normalized, after the clean-up psgs applies.
  That clean-up blanks comments, notes (`\toagent`, `\toself`, `\todo`, `\question`) and
  `\remove`, and unwraps `\add`. With `near`, the occurrence nearest to that label's display
  start is used. A tie is not placed.

Items at the same place share it: one marker and one card with a row per item. The anchors of
assumptions' scopes (where one is revoked, replaced or ends with a section) are placed too, for
the live links in assumption cards. The two ends of every quoted stretch are written into the
page as empty `<span class="vq" data-item="..." data-place="pN" data-edge="start|end">`. The
emitter's `marks` hook writes them, inside a text node where needed, split at a source-token
boundary.

**Data files.** `data/verification.js` registers `verification`, the index: `run`, `document`
(with `matches`, whether its digest is this document's), the report's address, the scenarios,
the places (`target`, an element id, or `quote`), and each item's plan fields and psgs `rollup`.
`data/items/<slug>.js` registers `items/<slug>`: one item's records, expected checks, structural
verdicts and assumptions in force. It is loaded when a card first opens that item.
`build.json` has `verification` (counts), and F6 lists `unplaced` and `scope_unplaced`.

**Interface.** A marker in the gutter, level with its item: beside a display's or a line's
number, in a box's header line, at the first line of a quoted stretch, or at the top of a float.
Shape carries psgs's state (design 7.2), and squares mark assumptions. A toy run
(`run.evidential: false`) draws `preview_state` in dashed outline with the word "toy", and the
top bar says "Toy run: not evidence". Hovering a marker gives the one-line state and tints a
quoted stretch. Clicking pins the card of its object:

- the equation, box, figure or table card, to which `reader.cardSections` adds the verification
  section;
- a statement card for a quoted stretch;
- for an implicit assumption, a card titled "Implicit assumption I1".

A card's verification section has one row per item, made of these parts:

- the checks grouped by method, each closed to one line and opening to the scenario, the numbers
  compared, psgs's figure and the rows;
- what has not run, or, for an item with no records, what will run;
- the assumptions it rests on, as live chips, and those in force at that point;
- the diagnosis;
- details, with a link to the item in the full report;
- the translation's notes, closed and labeled as written by an agent.

The view menu holds a key to the markers (added through `reader.menuExtras`), which the top
bar's toy-run notice opens. Text from records and from the translation is set in the interface's
sans-serif face, and only copies of the document keep its serif (design 1.2). What a record
compared is said from its own fields: the item's `measured_as` first, then a regression row's
coefficient against its target, or the two values, with the tolerance. An assumption card has its scope instead, with live links to where it is revoked, and its
status by scenario: the design's verdict, its reasons, and the measured checks. The
verification layer computes no state. Every phrase it shows is in `strings.js` under the `v`
keys.

```
make test-verify      # the synthetic document tests/fixtures/verify/verify.tex built with the three
                      # synthetic bundles of tests/verify_bundles.py (full, toy, plan only), and
                      # the scripted acceptance run tests/interface/verify.mjs; exit 1 on a failure
```

It writes the sites to `$(VERIFY)` and a screenshot of each state's card to `$(VERIFY_SHOTS)`.
`tests/test_verification.py` covers the stage itself: the clean source, quote search and `near`,
exact quote ends, and F6 passing, failing on an unplaced item, a wrong section or a wrong order,
and not run for another version.
