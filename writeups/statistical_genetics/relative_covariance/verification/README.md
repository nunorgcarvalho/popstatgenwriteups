# Verification of `relative_covariance.tex`

This folder translates the writeup into checks that popstatgensim (psgs) and pathMgr can run:
which assumptions hold in a simulation, and whether the document's results agree with
simulation, exact pedigree evaluation and symbolic path tracing. The format is defined in
popstatgensim's `docs/architecture/integration_design.md`, sections 4 and 5.

The `.tex` is input only. Nothing here edits it; anything found wrong in it is reported.

## Files

| file | what it holds |
|---|---|
| `document.yaml` | the `.tex` and the macros file it reads; the conventions (the user's rulings on how to read the document, as data); the tolerance policy; relation sets; notes the report prints |
| `symbols.yaml` | every symbol of the document, in its own LaTeX, bound to what psgs and pathMgr compute |
| `assumptions.yaml` | one entry per assumption or approximation box (34), plus the 13 assumptions the text relies on without a box (`I1` to `I13`): scope, what each justifies, and its checks |
| `claims.yaml` | one entry per checkable result, and the labeled displays that are definitions |
| `scenarios.yaml` | the simulations (each with a `toy` and a `full` profile; `rm` also has 100 effect redraws and 5 founder-allele redraws per population), the figure pedigrees and designed inbred pedigrees, and the path models for pathMgr |
| `Makefile` | the commands below |
| `report/` | the generated report (`index.html`, `results.json`), committed with its provenance (D-0037) |

Every entry is tied to the `.tex` by an anchor (a box id, a label, or a quoted fragment), never
by a line number, so the translation survives edits that do not change what it quotes.

## Running it

Activate the Python environment and put popstatgensim's `integration` branch (and pathMgr's,
for `make symbolic`) on the path; then, from this folder:

```
make sync       # after any change to the .tex: lists stale anchors, untranslated boxes, changed equations
make compile    # the compiled plan
make toy        # plan, simulate at toy sizes, judge (minutes)
make full       # the same at report sizes (hours)
make symbolic   # pathMgr on the claims that list the symbolic method
make report     # report/ from the last full run
```

Heavy outputs (the plan, measurement records, results) go to `$(OUT)`, by default a folder in
your scratch space, never into the repository. `make toy` is the check to run after every change
to the translation. For report sizes, `check plan` writes the studies as a requirements file that
simmgr can run on Slurm, and `check judge` reads the exported records back (design section 4.1).

`make sync` failing means the translation is stale. Its warnings are coverage: labeled displays
that are not yet claims or definitions, and boxes with no entry.

## Reading the results

An assumption's status in a scenario combines a **structural** predicate (read from the
simulation's specification: does the simulation guarantee it?) with **derived** checks (a
measured statistic inside a tolerance band) and, for `Large-Ne`, a **sensitivity** sweep over the
founder count. A claim is judged in each scenario and then given a diagnosis: `confirmed`,
`holds_despite` (it held although an assumption it rests on did not), `explained` (it failed
where an assumption failed), or `discrepancy` (it failed although every assumption held: the
one outcome that says something is wrong).

Some violations are intended and declared with `expect`: the linked-genome scenario `rm_linked`
breaks `Independent-assortment`, and assortative mating breaks `Random-mating` and, for mates,
`GE-indep-across`, `GE-joint-indep-across` and `Env-indep`.

One scenario exists for a test rather than for the document's setting: `screening_rm_uk`, a genome
of only 50 unlinked sites, on which realized kinship and genotypic similarity spread around their
pedigree expectation enough for the regressions of `Kinship-screened` and `Degree-screened` to
separate them.

## The user's rulings this translation applies

They are in `document.yaml` under `conventions` and in the notes of the entries. In short:
`rho_y` is the measured mates' correlation (D-0009); `\VAo` is the genic variance (D-0018);
tolerances are 2% for exact claims, 5% for approximations and 0.01 for predicted zeros, at three
standard errors (D-0032); `Unrelated-mates` and `Max-MRCAs` hold for the whole document (D-0033);
"breaks" revokes, for the named relations only, and boxes whose related text says "no assortative
mating" are revoked with `Random-mating`, provisionally (D-0034); random pairing of females with
males is random mating (D-0035); `g` is the value of the own genotype, dominance and gene-by-gene
interaction included, and `e = y - g` (D-0038).

## What is not checked yet

Entries marked `status: todo` (with a `reason`) need a quantity psgs does not have yet; their
anchors still count for coverage and scope. Active entries whose checks cover only part of the
statement say what is missing in their `note`. `make compile` prints the coverage counts.
