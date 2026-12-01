# The reader: what to look at in the critique build

**This build uses toy data.** The verification results come from small toy simulations that test
the machinery; they say nothing about the document. That is why red discrepancy triangles appear.
For example, the one on V_A ≈ E[V_A] in Section 2.3.2 is expected at toy size: the coefficient of
variation is 0.11 on 200 variants.

This is the first web view of `relative_covariance.tex` (design: popstatgensim
`docs/architecture/reader_design.md`; task T7). It is meant to show the document exactly as you
wrote it, and to add things only beside the text, when you ask for them. Every point you make
becomes a task for version 2.

## Opening it

The site is the folder `/n/scratch/users/n/nur479/psgw_reader/critique/`. There is also a packed
copy, `/n/scratch/users/n/nur479/psgw_reader/critique.tar.gz`.

- **On your laptop, simplest:** download the tarball (right-click it in VS Code's file explorer
  and choose Download), unpack it, and open `critique/index.html` in a browser. Nothing else is
  needed.
- **Through VS Code, without copying:** in a VS Code terminal on the cluster, run

  ```
  python3 /n/scratch/users/n/nur479/psgw_reader/critique/serve.py /n/scratch/users/n/nur479/psgw_reader/critique 8765
  ```

  VS Code offers to forward port 8765. If it does not, open the Ports view and add 8765. Then
  open <http://localhost:8765/>. The server answers only on this machine (other users of the node
  cannot reach it) and sends the page compressed (0.25 MB instead of 4.2 MB). Stop it with
  Ctrl-C. (`serve.py` is a copy of `reader/psgw_reader/serve.py`, placed in the folder for
  convenience.) Once the branch is merged, the command is `make serve OUT=<site> PORT=8765` from
  `reader/`. With no Python at hand, `python3 -m http.server 8765 --bind 127.0.0.1 --directory
  <site>` does the same without compression.

Chrome, Edge, Firefox and Safari all work. The page needs a second or two to set up, because it
is the whole document on one page.

## Where things are

- **Layout.** The outline is on the left; it follows your reading position, and clicking an
  entry jumps there. The article is in the middle, and pinned cards are on the right. Below about
  1200 px wide, the cards become a drawer (the "Cards" button in the top bar). Below about 900 px,
  the outline becomes a button (top left).
- **Previews and cards.** Hover over a reference such as an equation number like (2.14), a box
  id like `[Random-mating]`, a figure, a table or a citation to see it. Click to pin it as a card
  on the right. Clicking a card's title goes back to the object. Reopening an object moves its
  card to the top instead of duplicating it. Everything inside a card is live too. The number
  printed beside a display does not preview itself; clicking it copies a link to it.
- **Glossary.** Hover over a symbol inside any formula, or a dotted-underlined term in the prose,
  to see its glossary entry; click to pin it. By default only the first occurrence of each term in
  a section is underlined. Appendix D is rendered from `glossary.yaml`.
- **Verification markers.** Small glyphs sit in the right margin, beside equation numbers, box
  headers and the first line of checked sentences. Hovering one gives one line of status and tints
  a checked sentence. Clicking opens the card with a verification section: the checks grouped by
  method (each row opens to the scenario, the numbers compared and psgs's plot), what has not run
  yet, the assumptions the statement rests on, a diagnosis, and details with a link into the full
  report (copied into the site as `report/index.html`).
  - What was measured is stated first when the plan records it ("Measured: V_A against
    mean(V_A)"), followed by the numbers. For a regression row this reads, for example, "slope
    1.001 against 1 across 200 variants", with the tolerance after it.
  - Everything in a verification section that comes from the records or from the translation is
    set in the interface's sans-serif face, never the document's. That includes scenario
    descriptions, notes and reasons, and it is so that agent-written text is never mistaken for
    yours.
  - A scenario's description sits behind a closed "About this scenario (from the translation)".
  - On assumption cards, the simulations come first. Path models and pedigrees where the
    assumption is simply taken as given fold into one line ("assumed in 8 path models and
    pedigrees").
- **Key to the markers.** It is in the view menu, and clicking the "Toy run: not evidence"
  notice in the top bar opens it.
- **View menu** (`⋯`, top right). It has switches for underlines (first per section, all,
  none), markers, your notes (`\todo`, `\question`, `\toself`), tracked changes (`\add`,
  `\remove`), and the theme. Keys: `Esc` closes, `[` and `]` go to the previous and next section.
  The browser's Back button returns from a jump.

## What is toy data (decision U5)

The verification results come from **toy runs**: small simulations that test the machinery, not
evidence about the document. The top bar says "Toy run: not evidence". Every simulation result is
drawn in dashed outline and tagged "toy", and a card says "Toy run: ... Not evidence". Nothing from
a simulation is shown as confirmed. The bundle's inputs are listed in
`/n/scratch/users/n/nur479/reader_bundle/SOURCES.txt`.

Not toy, and therefore drawn solid:

- **Symbolic checks.** These come from pathMgr's exact covariances (for example the filled
  circle at (1.10)).
- **Design verdicts on assumptions.** A box's green square means that each scenario was designed
  to satisfy the assumption. It does not mean that a simulation measured it.

Of the 255 items, 133 are "not yet run" (hollow markers). Many of these do have toy results, which
is why they show dashed outlines.

## Known limitations and issues

- **Assumption cards count fewer scenarios than they list.** "Holds in 4 scenarios" appears
  above a list with 8 "design: holds" rows. The headline counts only the scenarios judged in this
  run; the list adds the design-only ones. popstatgensim's bundle now separates the two
  (`design_only`), but the reader does not yet use that field.
- **Gaps on the popstatgensim side** (being handed to a popstatgensim worker):
  - The record figures have no axis titles and too few tick labels. Some x-axis labels show
    truncated text such as `['m&#`, because psgs cuts its labels after escaping them.
  - Scenarios have no short human title, so cards show psgs's ids (`am_from_rm`, `rm_linked`).
    Hovering shows the description.
  - 30 items with simulation records have no `measured_as`: 28 assumptions, and claims R47 and
    R83. Their cards fall back to "left ..., right ...".
- **Not in version 1, by design:** search, the glossary view, the panel of assumptions in force,
  the verification summary panel, and staleness display (version 2 tasks I1 to I3).
- **Glossary matching.** 84 symbol forms (293 occurrences) are not linked, for example bare
  `m` and `p`, whose meaning (mate or maternal) is not guessed, and the path-diagram letters. Nine
  terms have no introducing bold or italic span to mark. `build.json` → `glossary` lists them all.
- **Equation (3.20).** In the PDF, the display is too wide for its number, so amsmath sets
  (3.20) on the line below. The reader keeps the number beside the display. This is the only
  numbered display whose layout differs from the PDF, and the design's author judged it
  acceptable.
- **Wide displays at narrow widths.** These are scaled down to no less than 80 % before they
  would scroll sideways. None scrolls at 800 px or wider.

## Review (T7): what was checked, by section

The checks were run on the build from the document at restructure 862c66f, the merged
`glossary.yaml` and the toy bundle.

- **Fidelity checks.** `make check`: F1 to F7 pass, and `build.json` has no warnings.
- **F8 contact sheets.** Every numbered display block (100) is shown beside its crop from the PDF:
  `/n/scratch/users/n/nur479/psgw_reader/f8/sheets/`. To rebuild them, run `make contact`.
- **Screenshots.** The whole document was walked at 1600 px light (top to Appendix B in full,
  Appendix D in part), and sampled at 1200 px dark and 800 px light, under
  `/n/scratch/users/n/nur479/psgw_reader/shots/walk-*`.
- **Layout audit.** A script checked all three widths for line breaks, overflow and markers.
  - Before the fixes it found a handful of line breaks between a formula and its punctuation at
    each width. Now there are none at 1600, 1200 or 800 px.
  - There is no horizontal page scroll.
  - No marker covers an equation number at 1200 px or wider.
  - At 800 px, two side-by-side marker buttons overlap an equation number by about 2 px. The
    glyphs themselves stay clear.

Section by section:

- **0 About.** Prose and lists read as in the PDF. Your `\toself`/`\todo` notes are shown in
  their colors.
- **1 Base model.**
  - All 49 numbered displays match the PDF (sheets 1 to 7), including both `align` blocks with
    a/b numbers.
  - Boxes are complete, and figures 1 to 4 match.
  - Captions of Figures 2, 4 and 6 and of Table 1 had lost a space between two formulas or
    before a term ("Figure 4:Founder", "proband i"). Fixed.
  - Tables 1 to 3 had their fixed-width columns too wide and their other columns stretched.
    Their widths now follow LaTeX's.
- **2 Random mating.** The 11 numbered displays match. The orange `\question` and purple
  `\toself` notes are shown.
- **3 Assortative mating.**
  - All 37 numbered displays have the same content as the PDF. The one layout difference is
    (3.20): its number sits beside the display rather than below it.
  - (3.18) and (3.27) are set against their numbers, as amsmath does for wide displays.
  - Tracked changes show as in the PDF.
  - 3.3 and 3.4 are empty headings, as in the source.
- **A Graphs, chains, and paths.** The tables of terms are now sized as in the PDF. Each term is
  underlined, since each is the first occurrence in the appendix.
- **B Path analysis.** (B1) to (B3) match. The `pathMgr` name was set larger than the text;
  fixed.
- **C, D and the references.** The glossary appendix and the reference list are complete. DOIs
  are links.

## Suggestions for your critique (not implemented)

These go beyond the design, so they are left for your decision:

1. **Assumption counts.** Use the bundle's new `design_only` field, so that an assumption's
   state line can say "Holds in 4 scenarios judged, 4 more by design".
2. **Statement chips.** Chips for quoted statements still show the translation's ids (R33).
   They could read "Statement in 2.4.1" or quote the sentence's first words.
3. **Shared marker rows.** Where two items share a row, one combined marker with a count could
   replace two side-by-side glyphs. This is mostly a narrow-window issue.
4. **Loading speed.** The page could render faster if each section were drawn only when it
   scrolls into view (`content-visibility`). That needs care with the outline and the markers.
   The page is 4.2 MB, almost all of it KaTeX's markup; dropping the `data-tex` copies of the TeX
   would save only 63 KB.
5. **Glossary underlines.** On first-per-section, Appendix A's term tables come out fully
   underlined. Tables could be excluded.
6. **Toy versus design styling.** Assumption boxes show solid design verdicts beside dashed toy
   results. A muted style for "design" could avoid reading them as measured.
