# DOC_TODO: recommended changes to `relative_covariance.tex`

A running list of changes to the document that agents' work has recommended. The author edits
the `.tex`; agents never do. This file only collects the recommendations so none gets lost.

**Line numbers** refer to `restructure` at `862c66f` (2026-12-02). Up to the appendices, that
commit's `.tex` is identical to `4bfcd8a`, so lines quoted elsewhere against `4bfcd8a` match.
Lines quoted against the older `f0d1518` (in the inventory's Parts 1-5) do not; each item
below has been re-checked against `862c66f` and gives its current line. When the `.tex`
changes, find an item by its quote rather than its line.

**Status.** **decided**: the author has already ruled on the point (a DECISIONS entry or an
answer relayed by the coordinator); what remains is writing it into the text. **open**: a
suggestion the author has not yet ruled on. Within each group, items run roughly by weight.

**Sources.**
- `task-…`: thesisMgr task files (`~/thesisMgr/tasks/`, `completed/`, `abandoned/`).
- `D-00xx`: thesisMgr `DECISIONS.md`.
- `C`, `V`, `Q`, `I` ids and "clash n": the inventory of this document,
  `docs/integration/psgw_v2_inventory.md` in popstatgensim (branch `integration`; Parts 1-5
  against `f0d1518`, Part 6 against `4bfcd8a`), task-20261130-174004 and task-20261201-030542.
- "translation": the notes in `verification/*.yaml` on this repository's `verification` branch.
- "glossary": the `review` and `draft` fields of `glossary.yaml`.

**How to add an item.** Append it under the group of its kind with the next free id of that
group (ids are never reused). Give: **Where** (section, label, line at a stated commit),
**Now** (a short quote), **Change**, **Why**, **Source**, and the status. Merge duplicates into
the existing item rather than adding a second one. When the author changes the `.tex`, move the
item to [Resolved](#resolved) with the commit that resolved it.

**Counts** (2026-12-02): 47 items. 9 carry an author decision: 3 fully decided (SC1, SC2, SC11)
and 6 where the reading is decided but the wording is open (SC3, SC4, SC5, SC7, SC8, DF6); 38 are
open suggestions (SC10 is one the author means to investigate). 9 earlier recommendations are
already resolved in the text.

---

## 1. Typos and wording slips

### TY1. "the denote" (open)
- **Where:** `sec:coalescence`, L673.
- **Now:** "We write $\Tchain^{(t)}(a)$ the denote the unique transmission chain"
- **Change:** "the denote" → "to denote".
- **Source:** coordinator brief for this file (task-20261202-011740).

### TY2. Missing backslash in `\Pinfo` (open)
- **Where:** Hierarchy of information, L1461.
- **Now:** "The genetic degree, `$\ddeg \in Pinfo$`, provides the least granularity"
- **Change:** `Pinfo` → `\Pinfo`. As written it typesets the italic letters "Pinfo".
- **Source:** inventory C7.

### TY3. "not younger than $t \geq t_B$" reads backward (open)
- **Where:** `sec:measures-relatedness`, L737.
- **Now:** "the parents of the proband have a \emph{recent common ancestor} (not younger than $t\geq t_B$)."
- **Change:** "(in a generation $t \geq t_B$)" or "(not older than the baseline generation $t_B$)".
  A recent ancestor lies at or after $t_B$, so it is *not older* than $t_B$; "not younger than"
  says the opposite of the formula next to it. See also DF5 and SC1.
- **Source:** glossary (`recent-common-ancestor`, review note); inventory S74.

### TY4. "The negative root" (open; noticed while compiling this file)
- **Where:** `sec:am-equilibrium`, after `eq:rhog-eq`, L2116.
- **Now:** "The negative root is the admissible one and the discriminant is never negative."
- **Change:** "The root with the minus sign (the smaller root) is the admissible one". Both
  roots of `eq:rhog-quadratic` are positive (their sum and product are positive), so "negative
  root" can be misread as a negative value. It also clashes with L1995 (Uniform-inflation),
  where "Only the positive root is admissible: the negative root gives a
  $\gamma^{(\mathrm{eq})}_k$ of the opposite sign" uses the words for the sign of the value.
- **Source:** this file's compilation (task-20261202-011740); not reviewed by another agent.

---

## 2. Possible mathematical errors

### MA1. `eq:gamma-closed` does not hold from the stated start (open)
- **Where:** `sec:am-compounding`, `eq:gamma-closed` (L1892-L1899), and the caption of
  `tab:am-recursion` (L1961). Note: the section is marked `\toself{I haven't fully revised the
  next two sections}` (L1789).
- **Now:** "with $\gamma^{(t)}_k = \beta_k$ for every $t \leq 0$, the base population having been
  reached without assortment." Caption: "which is what lets the second-order
  Equation~\eqref{eq:gamma-closed} start."
- **Change:** Start the closed form from the pair $\gamma^{(0)}_k = \beta_k$,
  $\gamma^{(1)}_k = \beta_k(1 + \tfrac12\rho_g^{(0)})$ (`eq:gamma-gen1`), i.e., state it for
  $t \geq 1$; or say that its last term is zero when $t - 1 < 0$. Adjust the caption to match.
- **Why:** At $t = 0$ the closed form replaces $D^{(0)}_{k/k}$ by
  $\rho_y (p_k q_k \beta_k)^2 / V_Y^{(0)}$, but generation $-1$ mated at random and
  `eq:D-gen0` gives $D^{(0)}_{k/k} = 0$. With the stated start it gives
  $\gamma^{(1)}_k = \beta_k(1 + \tfrac12\rho_g^{(0)}) - \rho_y p_k q_k \beta_k^3 / (2 V_Y^{(0)})$,
  not `eq:gamma-gen1`. Checked on the exact recursion: the error at $t = 0$ equals that term;
  from $t = 1$ on the closed form is exact to machine precision. The figure script's own
  numeric check (`make_figures.py::check_am_dynamics_numeric`) starts at $t = 1$, so it cannot
  see this.
- **Source:** inventory C8 and 6.7 item 1 (task-20261201-030542); translation note on
  `eq:gamma-closed`.

### MA2. `=` where the document's own rule asks for `≈` (open)
- **Where:** `sec:am-equilibrium`: `eq:VA-eq` (L2083, inside the VA-inflation box),
  `eq:hsq-eq` (L2093), `eq:rhog-quadratic` (L2106), `eq:rhog-eq` (L2113), the last two lines of
  `eq:D-eq` (L2128, after its `\approx`), and the second equality of `eq:covx-eq` (L2138).
- **Now:** L52: "Equations that follow directly from approximations use the approximation symbol
  ($\approx$), rather than the equality symbol ($=$)." The displays above follow from
  VA-inflation or Uniform-inflation but write `=`.
- **Change:** Write `\approx` at the first step that uses VA-inflation or Uniform-inflation (in
  `eq:hsq-eq` from the third expression on), or add a sentence saying that equilibrium
  quantities are written with `=` once VA-inflation is adopted. `eq:VA-eq` is the statement of
  the approximation itself; `=` there may be intended, which is worth saying either way.
  `eq:gamma-eq-approx` and `eq:VA-eq-correction` already use `\approx`.
- **Why:** The rule at L52; the verification judges these displays as approximations (5%) for
  now.
- **Source:** inventory C10 and V20; D-0057 (V20: the verification treats these displays as
  approximations); translation notes on R93-R98.

---

## 3. Attributions (which assumption a step rests on)

### AT1. Exchangeability of mothers and fathers attributed to Primary-AM (open)
- **Where:** `sec:am-dynamics`, after `eq:D-nongametic`, L1521 (L1603 at `f0d1518`).
- **Now:** "Since mothers and fathers are exchangeable under \assumptionid{Primary-AM}, swapping
  $m$ and $p$ does not change the covariance"
- **Change:** Name what makes them exchangeable. Primary-AM only fixes
  $\Corr[y_m, y_p] = \rho_y$, which is symmetric, but exchangeability also needs the two sexes to
  have the same distribution of every quantity involved (the Random-mating box lists "no
  modeling of sex"). Either add that as a clause (for example to Primary-AM or as a sentence
  citing the sex-free model), or attribute the symmetry to the model having no sexes.
- **Why:** As written, the step rests on an assumption that does not state it. A mating scheme
  that ranks the sexes differently (psgs's does) satisfies Primary-AM without being symmetric.
- **Source:** inventory I6; coordinator brief.

### AT2. Outbred-founders cited for uncorrelated founder allele states (open)
- **Where:** `sec:ibd-transmission`, L762.
- **Now:** "treat each founder allele as having its own independent effect that is completely
  uncorrelated with every other founder allele (\assumptionid{Outbred-founders})."
- **Change:** Outbred-founders (L709-L712) says founder alleles are not IBD; it says nothing about
  their *states* being uncorrelated. Cite or add an assumption for that (it is the
  within-individual and across-individual analog of Founder-equilibrium, L1633), or phrase the
  sentence as a modeling choice.
- **Why:** Structured founders, founders with linkage disequilibrium, or founders drawn from an
  assortative-mating equilibrium satisfy Outbred-founders but not this sentence.
- **Source:** inventory C4 and I3; translation note on Outbred-founders.

### AT3. `\VAo` written as the genic variance before Founder-equilibrium is stated (open)
- **Where:** `sec:am-dynamics`, after `eq:VA-from-gamma`, L1578; the box Founder-equilibrium is
  at L1633.
- **Now:** "Compared with $\VAo = \sum_k 2 p_k q_k \beta_k^2$, one of the two effect sizes is
  replaced by the marginal effect size."
- **Change:** Cite Founder-equilibrium (forward) and $\gamma^{(0)}_k = \beta_k$ here, or move the
  sentence after the box. `\VAo` is otherwise never defined in prose (only in `macros.sty`, as
  "additive variance in the base population"); see DF4.
- **Why:** `eq:additive-variance` defines $V_A$ as the realized $\Var[g]$; it equals
  $\sum_k 2 p_k q_k \beta_k^2$ only at Hardy-Weinberg and linkage equilibrium, which
  Founder-equilibrium supplies 55 lines later.
- **Source:** inventory C5 and S108, updated for `4bfcd8a` in this file.

### AT4. `eq:cov-geno-effects` needs joint independence that the boxes state pairwise (open)
- **Where:** `sec:rm-cov-geno-effects`, the sentence after `eq:cov-geno-effects`, L1254.
- **Now:** "The first step follows from \assumptionid{GE-joint-indep-within} and
  \assumptionid{GE-joint-indep-across}, which let us drop the conditioning on $\bX$ and $\bbeta$
  ... and \assumptionid{Env-indep}, which then makes $\E[e_i e_j] = 0$."
- **Change:** Dropping $\bX$ from $\E[e_i \mid \bX, \bbeta]$ needs $e_i$ independent of the
  *whole* genotype matrix jointly, and $\E[e_i e_j \mid \bX, \bbeta] = 0$ needs $e_i \perp e_j$
  given $\bX$. GE-joint-indep-within/across (L1231-L1240) state independence from one other
  individual at a time, and Env-indep (L244) is unconditional. Strengthen the boxes to joint
  statements, or note the gap in the sentence.
- **Source:** inventory Q2; translation note on R33/R34.

### AT5. `E[y_i y_j | I] = Cov[y_i, y_j | I]` needs an unstated zero conditional mean (open)
- **Where:** Cross-products, L1214-L1218.
- **Now:** "Because our phenotypes are zero-centered, the conditional covariance ... is equal to
  the expected conditional cross product"
- **Change:** Add that this needs $\E[y_i \mid \Iinfo_{ij}] = 0$ (centering gives only the
  unconditional mean), and that it holds for the conditioning sets used in Section 2.
- **Source:** inventory Q1; translation note on the claim at L1218.

---

## 4. Scope and consistency of assumptions

### SC1. Max-MRCAs: what "recent" means (decided, D-0050)
- **Where:** where $t_B$ is introduced (`sec:coalescence`, L694: "the coalescence graph
  restricted to alleles that are not older than some \emph{baseline generation}, $t_B$"), the
  boxes Unrelated-mates (L956-L959) and Max-MRCAs (L963-L974), and L737 (TY3).
- **Change (decided):** Say explicitly that "recent" is counted back from the present, the
  youngest generation (the sample), not forward from some founding generation, and that the
  depth is deliberately arbitrary and tailored to the sample: beyond some large degree, a
  relationship implies no detectable IBD in real data, so pedigree relationships older than
  that are effectively undetectable. The author's rationale (D-0050): the document is written
  from the present. The verification now uses three generations above the youngest
  (latest − 3, the depth of second cousins).
- **Why:** Read from the founders of a long pedigree, clause 3 of Max-MRCAs ("Every other recent
  common ancestor ... must be an ancestor of one of their MRCAs") fails for nearly every pair
  related through different lines (first cousins: 0.999 of pairs in the 12-generation pilot),
  and Unrelated-mates fails for every pair. Counted three generations back from the youngest,
  at most 0.2% of pairs of any relation break either box.
- **Source:** D-0050; `~/thesisMgr/notes/psgw_max_mrcas_options_20261201.md`;
  task-20261201-185132.
- **Decided (D-0056a):** the baseline stays deliberately loose. The "recent" horizon for pedigree
  structure (latest − 3 here) and $t_B$ for IBD and $N_e$ (the founders, D-0053) need not coincide;
  the text may say that the baseline is chosen per question. The author may later give a more
  satisfying definition of founders.

### SC2. $N_e$: keep the coalescent effective size; IBD since $t_B$ grows with time (decided, D-0055c)
- **Where:** `sec:rm-random-mating`: the box Large-Ne (L1185-L1190), the approximation
  Random-mates-unrelated (L1192-L1197), and `eq:var-x` (L1202-L1209).
- **Now:** "Define the \textbf{effective population size}, $N_e \in \R_{>0}$, as half the inverse
  of the probability of two alleles chosen at random from different individuals of the same
  generation being IBD"; "$\E[ f_{ik}] = \frac{1}{2 N_e}$"; `eq:var-x` line 3,
  "$2 p_k q_k \big(1 + \frac{1}{2 N_e}\big)$".
- **Change (decided):** Keep $N_e$ as the usual (coalescent) effective population size, i.e.,
  two alleles from different individuals of one generation coalesce in the previous generation
  with probability $\frac{1}{2N_e}$, and write the probability that they are IBD since the
  baseline as $\E[f] \approx \frac{t - t_B}{2 N_e}$. No new notation. Carry it into
  Random-mates-unrelated (display and justification) and into `eq:var-x`
  ($2 p_k q_k (1 + \frac{t - t_B}{2N_e}) \approx 2 p_k q_k$). "Large" in Large-Ne then means
  $N_e \gg t - t_B$, which the box could say.
- **Why:** IBD in this document is recent IBD (since $t_B$), so the probability that two random
  alleles are IBD accumulates with the generations since $t_B$. Defined through that
  probability, as now, $N_e$ depends on how far one is from $t_B$ and is not the standard
  quantity. In the pilot's random-mating population (20,000 per generation), the IBD
  probability between parents three generations after the founders was 3.75e-5, which is
  $3 / (2 \times 40{,}000)$ with 40,000 the population's classical drift $N_e$; the current
  definition gives 13,335 for the same population. The inbreeding of their offspring matched
  (ratio 1.02).
- **Decided (D-0056b):** for an offspring in generation $t_i$, use $t_i - 1 - t_B$ generations
  (from $t_B$ to the parents): $\E[f_{ik}] \approx \frac{t_i - 1 - t_B}{2 N_e}$. The exact form is
  $1 - (1 - \frac{1}{2N_e})^{t_i - 1 - t_B}$.
- **Source:** D-0055 (c); coordinator log 2026-12-02 01:18 (the author chose this option);
  task-20261201-185131, task-20261201-204333; D-0053 ($t_B$ = founders in the simulations).

### SC3. Unrelated-mates against Random-mates-unrelated (reading decided, D-0033; wording open)
- **Where:** `sec:rm-random-mating`, L1182-L1183 and Random-mates-unrelated (L1192-L1197).
- **Now:** "We could simply assume \assumptionid{Unrelated-mates}, which would mean that mates are
  unrelated ... However, we'll be more thorough and instead establish that random mating
  approximately results in \assumptionid{Unrelated-mates}"
- **Change:** Unrelated-mates (an exact assumption from L956, never revoked) stays in force for
  the whole document (D-0033). Reword so that Random-mates-unrelated reads as showing that
  Random-mating is approximately *sufficient* for Unrelated-mates, not as replacing it, and note
  that under assortative mating Unrelated-mates still holds while this approximation is no longer
  the argument for it.
- **Why:** As written, the approximation states $\E[f_{ik}] = \frac{1}{2N_e} > 0$ (with SC2,
  $\frac{t - t_B}{2N_e}$) right after an exact assumption that makes it 0, so a reader cannot tell
  which one is in force.
- **Source:** inventory C1 and V10; D-0033.

### SC4. Assortative mating's effect on the gene-environment boxes: explicit statements (decided in principle, D-0034; wording open)
- **Where:** `sec:am-first-gen-mates`, L1675 (mates); `sec:am-first-gen-offspring`, L1787
  (parent-offspring); `sec:am-model`, L1470 ("We now explicitly revoke the
  \assumptionid{Random-mating} assumption").
- **Now:** L1675: "One mate's environment is correlated with the other's genetic value and
  environmental value; $\Cov[e_m, g_p] = \dots$ and $\Cov[e_m, e_p] = \dots$". L1787: "causes the
  same genetic-environmental value correlation to appear in parent-offspring pairs".
- **Change:** Add explicit sentences revoking GE-indep-across, GE-joint-indep-across and
  Env-indep for mates (L1675) and GE-indep-across and GE-joint-indep-across for parent-offspring
  pairs (L1787), and probably for their ancestors (the author's remark in D-0034). At L1470, also
  list the boxes that go with Random-mating because their text ties them to it:
  Random-mates-unrelated (justified by Random-mating), Effects-genotype-independence (related:
  "no assortative mating"; L1282 says non-random mating violates it), Many-variants (justified
  "under random mating"), and Kinship-screened and Degree-screened if they are meant to.
- **Why:** By the scope rule (L48, L100) a box holds until it is "explicitly withdrawn". The
  `f0d1518` "breaks" sentences were removed in `4bfcd8a`, so the text now states covariances that
  contradict boxes still formally in force. D-0034 rules that breaking means revoking, for the
  named relations, "until the user writes explicit statements in section 3"; the verification
  anchors the revocations at L1675 and L1787 provisionally. D-0057 (V18) keeps them provisional:
  the author believes the cross-individual boxes fail for more than mates and parents (see SC10),
  so the final wording may be an approximation statement instead of revocations.
- **Source:** inventory C2, C12, V18; D-0034; D-0057; translation notes on GE-indep-across,
  Env-indep, GE-joint-indep-across.

### SC5. Random-mating and the two sexes (reading decided, D-0035; wording open)
- **Where:** box Random-mating, L1159-L1167.
- **Now:** "$\Pr[\dmu_{ij} = 1 \mid i, j \in \mathcal{M}]$ is the same for every pair $i \neq j$.
  Under monogamy, this probability is $(|\mathcal{M}| - 1)^{-1}$." Related: "no modeling of sex."
- **Change:** Optionally say that random pairing of females with males counts as Random-mating
  (D-0035), and note that the probability is then $(|\mathcal{M}|/2)^{-1}$ for opposite-sex
  pairs and 0 otherwise.
- **Source:** D-0035; inventory V4; translation note in `document.yaml`.

### SC6. Constant-freq against a finite $N_e$ (open; the author's own to-do)
- **Where:** box Constant-freq, L540-L545 (related: "no drift (i.e., infinite population size)");
  Large-Ne (L1185); "State of this document", third bullet (L176-L179).
- **Change:** Settle which reading Constant-freq states: the expectation
  $\E[G^{(u)}_{ik}] = p_k$ (which neutral drift leaves unchanged) or realized frequencies (which
  drift moves). The author's to-do already names this; the verification currently reads it on
  realized frequencies.
- **Source:** inventory C3, V1, V2; "State of this document".

### SC7. What $t = 0$ and "founders" mean in Section 3 (reading decided, D-0057; wording open)
- **Where:** `sec:am-dynamics`, L1498 ("starting with a randomly-mating population that then
  switches to primary assortative mating at generation $t=0$"); `sec:am-first-gen-mates`, L1630
  ("We begin at the founder generation, $t=0$") and the box Founder-equilibrium (L1636: "founders
  descend from many generations of random mating"); `sec:coalescence` and Outbred-founders
  (L710: alleles of the baseline generation $t_B$ are "called founder alleles").
- **Decided (D-0057):** the document's $t = 0$ is the founders, with assortment from the first
  mating; the "switch from random mating to assortative mating at $t=0$" wording (L1498) conveys
  that the founders themselves have random-mating ancestry.
- **Change:** Make the text say it: at L1498 (and L1630), that the founders at $t = 0$ descend from
  a randomly mating population and mate assortatively from the first mating, so "switches" is not
  read as a random-mating phase inside the model. Also say whether these founders (generation
  $t = 0$) are the same generation as Section 1.6's baseline $t_B$ (the translation takes $t_B$ as
  the founders, D-0053), or use a different word for one of them.
- **Why:** "Founders" names two generations that coincide only if the baseline is placed where
  assortative mating starts. The verification now reads $t = 0$ as the simulation's founder
  generation.
- **Source:** inventory V16 and clash 13; D-0057; translation `scenarios.yaml` and `document.yaml`.

### SC8. "Throughout this section": which section (reading decided, D-0057; wording open)
- **Where:** `sec:am-dynamics`, Commonly-used terms, L1512-L1513.
- **Now:** "Throughout this section, assume all quantities are their expectations conditioned on
  $\Pinfo$ and $\bbeta$ unless stated otherwise."
- **Decided (D-0057):** the sentence is scoped to the AM-dynamics subsection that relies on path
  analysis (`sec:am-dynamics`, L1494 to L2141), not all of `sec:am`. Path analysis gives the
  pedigree and $\bbeta$, not the genotypes or the transmission.
- **Change:** Write the scope and the conditioning explicitly. Say "in this subsection" in place of
  "throughout this section", and say that the path-analysis results condition on $\Pinfo$ and
  $\bbeta$ and average over genotypes $\Ginfo$, environments $\Einfo$ and transmission states
  $\Tinfo$. The sentence before it (L1512) already says it ("akin to conditioning on the pedigree
  ... but averaging across ..."), but the next sentence then says all quantities are "expectations
  conditioned on $\Pinfo$ and $\bbeta$", which reads as if no averaging happened. Later
  subsections (`sec:am-rel-values`, `sec:am-rel-geno`) should state what they condition on where
  it differs ("given the path", "given the path and transmission", "given the path and
  genotypes").
- **Source:** inventory V17 and I14; D-0057; translation implicit I14.

### SC9. AM-equilibrium has no end (open, low)
- **Where:** box AM-equilibrium, L1972; Appendix B caption of `fig:path-diagram-example`
  (L2316-L2318).
- **Change:** Optionally scope AM-equilibrium (or say that appendix examples do not assume it).
  By the scope rule it is in force through the appendices, where the path-diagram caption is a
  first-generation result ($t = 0$ to 1), not an equilibrium one.
- **Source:** inventory C9.

### SC10. Cross-individual gene-environment independence as an approximation (open; to investigate)
- **Where:** boxes GE-indep-across, GE-joint-indep-across and Env-indep (the cross-individual
  gene-environment boxes); `sec:am-first-gen-mates`, L1675 (mates); `sec:am-first-gen-offspring`,
  L1787 (parent-offspring); `sec:am-model`, L1470.
- **Now:** The text states covariances that contradict these boxes for mates (L1675) and for
  parent-offspring pairs (L1787); the translation revokes them for those two relations,
  provisionally (SC4).
- **Change (the author's plan, D-0057):** After the accumulation under assortative mating is shown
  (`sec:am-dynamics`), state cross-individual gene-environment independence as an approximation
  that is broken for mates and parent-offspring pairs, instead of listing revocations. The author
  believes the boxes fail for mates, lineal relatives, mates of lineal relatives and so on, and
  means to investigate how far the failure reaches before choosing the wording; so SC4's explicit
  revocation sentences wait on this.
- **Why:** The author's belief is that the covariance between one individual's environment and
  another's genetic value reaches every pair connected through a mating, not only mates and
  parents. Naming only two relations (the translation's reading, V18) would leave the boxes in
  force for the others.
- **Source:** D-0057 (V18); inventory V18, C2, C12; SC4.

### SC11. Any future GxG must be a deviation from the additive component (decided, D-0057; a note)
- **Where:** boxes Additivity (L266-L271: "no gene-gene interactions (e.g., epistasis)"),
  Linearity (L280-L285), and the variance components, `eq:additive-variance` and `eq:heritability`
  (L379-L392).
- **Decided (D-0057):** Linearity excludes GxG; $V_A$ and $h^2$ are additive (narrow-sense, L399).
- **Change:** No edit now. If a later version adds gene-by-gene interaction, model it as a
  deviation from the additive component (a separate term in $g_i$ orthogonal to the additive
  part), so that $V_A$ and $h^2$ keep their meaning as the additive variance and the narrow-sense
  heritability. A sentence to that effect where Additivity or Linearity is stated would record it
  (optional).
- **Why:** With GxG folded into the genetic value without a separate term, $\Var[g_i]$ would no
  longer be the additive variance, and $h^2 = V_A / V_Y$ would stop being the narrow-sense
  heritability that the text describes (L399) and that the results of Section 3 use.
- **Source:** D-0057 (D-0038 leftovers); D-0038.

---

## 5. Undefined or unclear terms

### DF1. "proband" is used but not defined (open)
- **Where:** `sec:pedigree-paths`, L495 (first use, bold: "between \textbf{probands} $i$ and
  $j$").
- **Change:** One clause, e.g., "each of the two individuals whose relationship is studied".
- **Source:** glossary (`proband`, draft); coordinator brief.

### DF2. "focal allele" is used but not defined (open)
- **Where:** `sec:ibd-pedigree`, L897.
- **Now:** "starts from the ancestral allele of generation $t$ down to the \emph{focal allele}
  $\mathring{x}_{ik}^{(u)}$."
- **Change:** One clause, e.g., "the allele whose descent is being traced (the sink of the chain)".
- **Source:** glossary (`focal-allele`, draft); coordinator brief.

### DF3. $t_a$ is used but not defined (open)
- **Where:** `sec:coalescence`, L673-L674 ("where $t \leq t_a$"); $t_i$ is defined at L481.
- **Change:** Add "where $t_a$ is the generation of the individual carrying allele $a$".
- **Source:** glossary (`generation-of-individual`, review note); inventory S66.

### DF4. "base population" and `\VAo` are not defined in prose (open)
- **Where:** first uses in `sec:am-dynamics` and `tab:am-recursion` (caption L1961, column
  header L1912 "base pop."); `\VAo` from L1578 on.
- **Change:** One sentence defining the base population (the randomly mating generations
  $t \leq 0$) and saying that its quantities carry a $(0)$ superscript, as in `\VAo`. See AT3.
- **Source:** glossary (`base-population`, draft); inventory S108.

### DF5. "recent common ancestor" (open; see TY3 and SC1)
- **Where:** L737 (introduced in italics).
- **Change:** Once TY3 is fixed, the definition is "a common ancestor in a generation
  $t \geq t_B$"; SC1 says how $t_B$ is chosen.
- **Source:** glossary (`recent-common-ancestor`, draft).

### DF6. Two definitions of genetic degree (reading decided, D-0057; wording open)
- **Where:** `eq:genetic-degree` (L1038-L1046: a path length, integer, for a well-behaved
  pedigree) against `eq:degree-kinship` (L1052, $-\log_2 \widehat\pi_{ij}$), which Appendix A
  (L2223) and `fig:fractional-degree` (L2456: "$\ddeg_{ij} = -\log_2 \tfrac38 \approx 1.42$") use
  for any pedigree. The stated domain is $\R_{\geq 0} \cup \{\infty\}$.
- **Decided (D-0057):** use the appendix definition, $-\log_2 \widehat\pi_{ij}$, as the general
  genetic degree.
- **Change:** Adopt it in the main text: state `eq:degree-kinship` as the definition and
  `eq:genetic-degree` (the path length) as its value in a well-behaved pedigree, that is, under
  Unrelated-mates and Max-MRCAs, where the integer degrees of the textbook classes come out.
  The stated domain $\R_{\geq 0} \cup \{\infty\}$ then matches the definition.
- **Source:** inventory C6; D-0057; listed among the author's items in the coordinator log
  (2026-12-01).

### DF7. `u(i)` is never stated (open, minor)
- **Where:** `sec:transmission-alleles`, L558 ("one of the two alleles of $u(i)$").
- **Change:** Add "where $u(i)$ is $i$'s parent of origin $u$, i.e., $m(i)$ or $p(i)$". $m(i)$
  and $p(i)$ are defined at L482.
- **Source:** task-20260930-154854 (drafting rounds 4 and 5, flagged in chat).

### DF8. "the lineal chain" assumes there is only one (open, minor)
- **Where:** `sec:lineal-chains`, L486.
- **Now:** "For an ancestor $j$ of $i$, the \emph{lineal chain} $\Lin(j,i)$ is a directed run from
  $j$ (the source) to $i$ (the sink)"
- **Change:** "a lineal chain", or note that it is unique only without inbreeding (e.g., when
  $i$'s parents are siblings, two runs lead from a grandparent to $i$). $\dlin_{ij}$ is well
  defined either way.
- **Source:** task-20260930-154854 (drafting round 6, flagged in chat).

### DF9. Notation list in Section 0 omits tilde, ring, $\perp$ and the second meaning of hats (open)
- **Where:** "Terminology and notation", the itemized list, L118-L126 (hats at L124).
- **Now:** "A term with a hat (e.g., $\widehat{x}$) often implies that it is estimating the
  quantity below the hat."
- **Change:** Add the conventions that the STYLE GUIDE states only to agents: a tilde marks a
  standardized quantity; a ring marks a founder allele; $\perp$ marks a residual; and a hat also
  means "most recent" ($\hat t_{ij}$, $\widehat{\mathcal{A}}_{ij}$), on purpose.
- **Source:** glossary (`tilde`, `ring`, `perp`, review notes); inventory clash 9.

### DF10. $\Binfo$: "functional" or "biological"; and $\bbeta \in \Binfo$ (open, minor)
- **Where:** L348 ("a variant $k$'s \emph{functional information}, $\Binfo_k$"), against L403
  ("biological ($\Binfo$)") and `tab:info-categories` L1070 ("Biological"); L1464 ("effect sizes,
  $\bbeta \in \Binfo$").
- **Change:** Use one name. At L1461-L1464, consider "determined by" instead of $\in$ for
  $\bbeta$: the STYLE GUIDE says parameters are not information, and $\beta_k$ is a function of
  $\Binfo_k$ (L354).
- **Source:** inventory C7 and clash 8.

### DF11. Unnamed objects that the glossary had to name (open, low)
- **Where:** the residual $g^{\perp}_i$ (`eq:g-transmit`, called "the residual"); the matrix form of
  a path diagram (`eq:ram`, "the matrix identity"); $\mathcal{M}$ in Random-mating (L1161),
  unnamed and also used as $\mathcal{M}(i)$ in the do-not-edit "Mating model" draft (L1136); the
  directed acyclic graph (L479), named but not defined.
- **Change:** Optional: name them in the text, or confirm the glossary's names (GL1).
- **Source:** glossary (`genetic-value-residual`, `path-diagram-matrices`, `mating-pool`,
  `directed-acyclic-graph`); inventory clash 1.

---

## 6. Notation clashes

### NO1. $j$ as a site index (open)
- **Where:** `sec:am-compounding`, L1891 ("$\VAt = \sum_j 2 p_j q_j \beta_j \gamma^{(t)}_j$") and
  `eq:gamma-closed` (L1892-L1897).
- **Change:** Use $l$ (the document's second variant index, L125) for the summed site. Everywhere
  else $j$ is the second individual of a pair.
- **Source:** inventory clash 11.

### NO2. $i$ as the parent in `eq:D-gametic-recursion` (open)
- **Where:** L1832-L1835.
- **Now:** "using Equation~\eqref{eq:x-from-D} for the parent's genotype covariance\add{, where
  $i$ is the generation-$t$ parent}."
- **Change:** Write the parent as $u(i)$ (as in L558), so that $i$ stays the offspring, as in the
  rest of the subsection (e.g., $x^{(m)}_{ik}$, L1704-L1708).
- **Source:** inventory clash 12.

---

## 7. Loose or unsupported statements (lower priority)

### VG1. "guaranteed to be smaller" is not shown (open)
- **Where:** `sec:am-equilibrium`, after `eq:VA-eq-drag`, L2073.
- **Now:** "the error in this discarded term is guaranteed to be smaller than the error in the
  term we are approximating."
- **Change:** Show it, or soften to "is expected to be". Numerically it holds (residual of
  `eq:VA-eq-correction` 1.4e-5 against 2.7e-3 for `eq:VA-eq`), but that is not a proof.
- **Source:** inventory Q3.

### VG2. `tab:am-recursion` caption (open)
- **Where:** caption, L1957-L1961.
- **Now:** "Every column gives that generation's own value"; "The three recursions therefore reach
  back to $t-1$"; "of which only $\gamma$ is a recursion the others do not feed: the two
  disequilibrium coefficients are read off it".
- **Change:** (a) The segregation-variance row is labeled $x^{\perp(u)\,(t+1)}$ (L1934), i.e.,
  generation $t+1$'s residual in terms of generation-$t$ quantities; say so, since it is the
  exception to "that generation's own value". (b) The $\rho_g^{(t)}$ cell of the $t \leq 0$
  column ($\rho_y h^2_0$) holds at $t = 0$ only ($\rho_g^{(t)} = 0$ for $t < 0$). (c) The "only
  $\gamma$ is a recursion" sentence is hard to parse, and $D^{(t)}_{kl}$ has its own recursion
  (`eq:D-gametic-recursion`); it can be read off $\gamma$'s history, so the sentence is loose
  rather than wrong.
- **Source:** inventory V23 and Q4; D-0057 (V23: the verification reads the column as in (a) and
  (b)). The wording stays open.

### VG3. "Large" and "not close to zero" have no threshold (open)
- **Where:** Large-Ne (L1188: "large for the purposes of downstream approximations"), Large-Me
  (L2016: "$M_e \gg 1$"), Moderate-AM (L2021: "$1 - \rhogeq$ is not close to zero").
- **Change:** Optional: tie each to the error term it controls (the VA-inflation justification
  already gives $\rhogeq / [2(1 - \rhogeq) M_e]$; for Large-Ne, $(t - t_B)/(2N_e)$ after SC2).
- **Source:** inventory V7 and V21; D-0057 (V21: the verification runs sensitivity sweeps).

### VG4. The contraction argument is heuristic (open, low)
- **Where:** `sec:am-compounding`, L1904.
- **Now:** "The leading factor $\tfrac12(1 + \rhogt)$ is less than one whenever $\rhogt < 1$, which
  makes the update a contraction near such a point"
- **Change:** Note that the update also acts through $\VAt$ inside $\rhogt$, so the factor alone
  does not make it a contraction; soften or complete the argument.
- **Source:** inventory 6.7 item 5 and R83.

### VG5. "Hierarchy of information" is qualitative (open, low)
- **Where:** L1457-L1465.
- **Change:** Optional: say what "granularity" orders, e.g., the variance of $y_i y_j$ explained
  by the conditional expectation, which increases down the list (the verification's reading).
- **Source:** inventory V15; translation note on the hierarchy claim.

### VG6. The dominant path's "best" is deferred to sections not yet written (open, low)
- **Where:** `sec:pedigree-paths`, L533-L534 ("The exact meaning of ``best'' depends on the
  specific applications discussed later").
- **Change:** Fill in once `sec:am-probands` is written, or give the working definition now (the
  path with the largest covariance contribution is what psgs uses).
- **Source:** inventory V8.

### VG7. What an expectation averages over (open, low)
- **Where:** L370-L374 ("The randomness we're modeling is driven by our uncertainty in
  distinguishing individual variants"); Section 3 settles it locally at L1512-L1513 (SC8).
- **Change:** Optional: one sentence saying whether a moment averages over individuals of one
  population, over variants, or over replicate populations.
- **Source:** inventory V5 and I1.

---

## 8. Implicit assumptions the derivations use without a box (open; the author's call)

Each could become a box, a clause in an existing box, or stay as prose. Listed so the choice is
made once.

### IM1. Candidates
| id | What the text relies on | Where |
|---|---|---|
| I3 | Founder allele states are uncorrelated (see AT2) | L762 |
| I4 | Non-IBD allele pairs have an expected cross-product of 0 because Random-mating makes the individuals on non-overlapping chains "roughly at random" (v1 boxed this as `Non-IBD-indep`) | L1382-L1384 |
| I6 | Mothers and fathers are exchangeable (see AT1) | L1521 |
| I8 | $V_E$ does not change across generations (no $(t)$ on $V_E$) | L1581, `eq:hsq-t` |
| I9 | The population's mean genetic value is approximately zero (an unboxed approximation, justified by Large-Ne) | L1335-L1336 |
| I10 | The $M$ genotyped variants include all causal variants (stated in prose) | L1227 |
| I15 | The individuals who mate carry their generation's within-individual covariances: matching decides who pairs with whom, not who mates (stated in `f0d1518`, now used without saying so) | L1674, L1812-L1814 |

- **Source:** inventory 2.4 and 6.3.4.

---

## 9. Structure and housekeeping

### HK1. Appendix A (`app:vocabulary`) and the glossary overlap (open)
- **Where:** Appendix A "Graphs, chains, and paths" (L2182-L2287) and Appendix D, whose
  generated glossary has a table of the same title ("Graphs, chains, and paths", 30 entries);
  the STYLE GUIDE note at L156 ("GRAPH OBJECTS (reader-facing version: Appendix app:vocabulary;
  keep the two in step)").
- **Change:** Choose one home for the definitions: either keep Appendix A as the explanation (its
  three groups, conventions and the "share no other allele" discussion) and let the glossary
  carry the one-line definitions with a pointer to it, or drop the graph objects from the
  glossary and point to Appendix A. Update the STYLE GUIDE note, which now has three places to
  keep in step (the note, Appendix A, `glossary.yaml`).
- **Source:** task-20261201-153152 (glossary brief); coordinator brief.

### HK2. "State of this document" is partly out of date (open)
- **Where:** `\subsection{State of this document}`, L169-L201.
- **Change:**
  - "Expand out the Terminology and notation appendix stub": done; the appendix now inputs the
    generated glossary (`862c66f`). Remove the bullet.
  - "(Have AI) write a notebook/set of scripts that are parallel to the document and validate the
    theory using simulations": under way; the translation and verification report live on the
    `verification` branch (`verification/`), and the full-size run is pending
    (task-20261202-010134). Update or remove once the full run lands.
  - "Include the Section~\ref{sec:am} content found in v1": first generation, compounding and
    equilibrium are in (`4bfcd8a`); the relatives subsections (`sec:am-rel-values`,
    `sec:am-rel-geno`) are still headings.
  - "Revise the Appendix": still open (Appendix A carries `\toself{Mostly Claude-written, need to
    revise}`).
- **Source:** coordinator brief; task-20261201-153152.

### HK3. Revision markup left in the source (open; expected while the revision is open)
- **Where:** 20 `\add{}`, 8 `\remove{}` and one `removed` block (L1821-L1829), all in Section 3.
- **Change:** Strip them once the revision is accepted (the STYLE GUIDE says so). The verification
  quotes sentences that contain `\add{...}` (e.g., L1835, L2006, L2073), so its quotes are
  refreshed when the markup goes.
- **Source:** inventory C11.

---

## 10. Glossary entries for the author to review (`glossary.yaml`, not the `.tex`)

### GL1. Draft entries and review notes (open)
Eight entries were composed for the glossary rather than taken from the text (marked with a
dagger in the appendix): `genetic-value-residual`, `directed-acyclic-graph`, `focal-allele`,
`path-diagram-matrices`, `proband`, `recent-common-ancestor`, `mating-model` (quoted from the
do-not-edit "Mating model" draft), `base-population`. Seven more carry a review note:
`generation-of-individual` (DF3), `mating-pool` (DF11), `effective-number-of-variants` (the
O'Connor et al. citation is plain text in a text field), `parents`, `tilde`, `ring`, `perp`
(DF9). The author approved merging the glossary and said more specific critiques would follow
once the web view exists. The `.tex`-side changes these imply are DF1-DF5, DF9 and DF11 above.
- **Source:** task-20261201-153152; `glossary.yaml`.

---

## Resolved

Recommendations from earlier work that the current text (`862c66f`) already addresses.

- **R1.** `f0d1518` L1548 attributed the founders' Hardy-Weinberg and linkage equilibrium to
  Random-mating and Independent-assortment ("since the mates are themselves the offspring of
  random mating"; inventory I2). Since `4bfcd8a` the box Founder-equilibrium (L1633) states it.
- **R2.** The temporary two-variant genome of `f0d1518` (inventory I12) was lifted in `4bfcd8a`.
- **R3.** $\mu$ as co-path coefficient against "$\rho_y$ is often written as $\mu$" (clash 6):
  L1482 now says "(not to be confused with our placeholder co-path coefficient $\mu$...)".
- **R4.** The Terminology and notation appendix stub is replaced by the generated glossary
  (`862c66f`); the matching "State of this document" bullet is HK2.
- **R5.** The "breaks" sentences that did not revoke (inventory C2) were removed in `4bfcd8a`;
  the covariances they described remain, which is SC4.
- **R6.** Drafting round 12 (task-20260930-154854): the sign of $f_i$ was flipped; now
  $f_i := \pi_{ii} - 1 = 2\Theta_{ii} - 1$ (L741).
- **R7.** Drafting round 13: "distinct" in the IBD definition excluded self-IBD; now "Alleles are
  considered to be IBD with themselves" (L706).
- **R8.** Drafting round 13: $t_B$ inside the general coalescence definition contradicted
  "guaranteed to exist"; now the coalescence point is guaranteed in a finite population (L681)
  and the recent coalescence graph is introduced separately (L694).
- **R9.** Drafting round 6: the consequence sentence of No-mating-loops was wrong; now "two nodes
  in the same tree are joined by exactly one run of edges that visits no node twice" (L446).

Out of scope: findings about `relative_covariance_v1.tex` (tasks of July to September 2026) are
not listed; v1 is obsolete, and the v2 rewrite has superseded them.
