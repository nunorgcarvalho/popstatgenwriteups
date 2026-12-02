# relative_covariance.tex: verification (full run)

## What was checked

- document: `../relative_covariance.tex`
- document digest: `37d709fcd55856f3a9edc7a1fd2cedc6449f8c0f66b99856d689da984c7a036e`
- commit: `862c66f`
- plan digest: `e294423e1989607090f55767cb888053482c2f3321f2bc710be553589443d408`
- tools: pathmgr 0.0.1, popstatgensim 0.2.0b0
- profile: full
- replicates: am_from_rm 4, 6; relatives_am 6; relatives_am_uk 6; relatives_rm 6; relatives_rm_uk 6; rm 6, 10; screening_rm_uk 20
- seeds: rm/full {'project': 101, 'replicate': 0, 'value': 6824455599859723}; rm_linked/full {'project': 102, 'replicate': 0, 'value': 5059912733733559}; am_from_rm/full {'project': 201, 'replicate': 0, 'value': 926513311111194}; relatives_rm/full {'project': 301, 'replicate': 0, 'value': 5898619960393658}; relatives_rm_uk/full {'project': 302, 'replicate': 0, 'value': 7865338905161083}; relatives_am/full {'project': 303, 'replicate': 0, 'value': 7553652430718034}; relatives_am_uk/full {'project': 304, 'replicate': 0, 'value': 852954222357921}; screening_rm_uk/full {'project': 305, 'replicate': 0, 'value': 6984522217766752}

## Scenarios

| scenario | profile | individuals | sites | generations | replicates |
|---|---|---|---|---|---|
| Random mating (rm) | full | 20000 | 2000 | 5 | 6 populations x 100 traits draws x 5 founders draws |
| Random mating on a linked genome (rm_linked) | full | 20000 | 2000 | 5 | 2 |
| Assortative mating from random mating (am_from_rm) | full | 20000 | 2000 | 21 | 6 |
| Random mating: relatives (relatives_rm) | full | 20000 | 1000 | 13 | 6 |
| Random mating: relatives (UK matching presets) (relatives_rm_uk) | full | 20000 | 1000 | 13 | 6 |
| Assortative mating: relatives (relatives_am) | full | 20000 | 1000 | 13 | 6 |
| Assortative mating: relatives (UK matching presets) (relatives_am_uk) | full | 20000 | 1000 | 13 | 6 |
| Random mating on 50 sites (kinship screening) (screening_rm_uk) | full | 20000 | 50 | 5 | 20 |
| Step-siblings (figure pedigree) (fig_step_sib) | pedigree | - | - | - | - |
| Path example (figure pedigree) (fig_path_example) | pedigree | - | - | - | - |
| First cousins (figure pedigree) (fig_ibd_cousins) | pedigree | - | - | - | - |
| Half-siblings whose fathers are brothers (figure pedigree) (fig_fractional_degree) | pedigree | - | - | - | - |
| Double half-cousins (figure pedigree) (fig_double_half_cousins) | pedigree | - | - | - | - |
| Half-sibling mating (pedigree) (ibd_cpaths_half_sib_mating) | pedigree | - | - | - | - |
| Double first cousins mating (pedigree) (ibd_cpaths_double_cousins) | pedigree | - | - | - | - |
| Repeated full-sibling mating (pedigree) (ibd_cpaths_repeated_sib_mating) | pedigree | - | - | - | - |
| Designed pedigree: full siblings with an inbred parent (designed_inbred_sibs) | pedigree | - | - | - | - |
| Mates in the first assortative generation: genetic and environmental values (pm_mates_t0) | path_model | - | - | - | - |
| Mates in the first assortative generation: alleles (pm_mates_t0_alleles) | path_model | - | - | - | - |
| Child of the first assortative mates: alleles (pm_offspring_alleles_am1) | path_model | - | - | - | - |
| Mother and child under assortative mating (pm_parent_offspring_am1) | path_model | - | - | - | - |
| Parent-offspring trio: genetic-value transmission (pm_g_transmit) | path_model | - | - | - | - |
| One generation of alleles with related, possibly inbred parents (pm_one_gen_alleles) | path_model | - | - | - | - |
| Step-siblings under assortative mating: genetic values (pm_fig_step_sib) | path_model | - | - | - | - |
| First cousins under random mating: genetic values (pm_fig_ibd_cousins) | path_model | - | - | - | - |

## Coverage

- boxes: 40
- boxes skip: 0
- boxes todo: 0
- boxes translated: 40
- boxes untranslated: 0
- claims: 159
- claims active: 131
- displays: 122
- displays claims: 67
- displays definitions: 39
- displays in boxes: 2
- displays skipped: 14
- displays unclassified: 0
- symbols: 123
- symbols todo: 3
- symbols todo ids: [N_o, M_T, A_hat]
- claim `fig:step-sib/chains` todo: The caption's other values (distance 2 to a mate's other mate, (A,C) and (B,D); 3 across the chain, (A,D); infinite between every pair of offspring) name pairs that no relation of psgs's registry selects (there is no "mate's other mate" relation), and a mean over infinite distances is not a number. Needs pairs given by figure individual, or a fraction such as fraction(d_mu > 10; pairs=half_siblings+step_siblings) agreed with the user.
- claim `fig:path-example` todo: The claim is a sequence of chains, not a number; checking it on the figure's pedigree (fig_path_example) needs path enumeration with two mating chains (gap G6) and the chain out-degree N_o (to_do in symbols.yaml).
- claim `eq:allele-transmit` skip: subequations block: eq:allele-transmit-resid is a definition and eq:allele-transmit-T a claim.
- claim `R13` todo: Prose with no equation. Its operational form, the IBS indicator is 1 on every allele pair whose IBD state is 1, needs the per-site IBD state Theta_uv and the allele-pair IBS indicator, both to_do in symbols.yaml. True by construction in psgs (method self).
- claim `eq:pedigree-coefs` skip: subequations block: its lines are the claims eq:kinship-hat and eq:inbreeding-hat.
- claim `fig:ibd-one-gen` skip: A path diagram; its consequences are checked through tab:ibd-one-gen and eq:founder-resid-var (and symbolically by pathMgr's figure script).
- claim `R21` todo: Prose about realized transmission chains, which have no symbol or psgs variable. The operational form (the frequency with which a given ancestral allele reaches a descendant at a site, per lineal distance) needs per-site origin tracing (gap G7).
- claim `eq:ibd-cpaths` todo: A sum over a set of coalescence paths (`\sum_{\Cpath \in \Cset(...)}`) is outside the LaTeX subset, and psgs has no coalescence-path enumeration (gap G8). Method pedigree on the figure script's three inbred pedigrees (scenarios ibd_cpaths_*).
- claim `eq:kinship-cpaths` todo: As eq:ibd-cpaths (a sum over coalescence paths; gap G8).
- claim `eq:well-behaved-cpaths` todo: Set-builder notation over transmission-state vectors, outside the LaTeX subset; needs coalescence-path enumeration and the MRCA machinery (gaps G3, G8). Method pedigree: on fig_ibd_cousins (well-behaved, the constraints hold) and on the three inbred ibd_cpaths_* pedigrees, where Unrelated-mates fails and the constraints need not hold.
- claim `tab:info-categories` skip: A descriptive table of the information categories; nothing to check.
- claim `tab:info-flow` skip: A descriptive table of how information categories affect each other; nothing to check.
- claim `eq:cov-geno-sum` skip: A line of the derivation whose only content is that an expectation is linear: the double sum over sites of E[beta_k beta_k' | p_k, p_k'] x_ik x_jk' does not separate (design 5.8). The checkable content is in the lines around it, eq:cov-geno-diag (the diagonal, where the effects are uncorrelated) and the law of the effect-size moments (R37).
- claim `R46/kinship` skip: This is the statement of the box Kinship-screened; its test (a conditional regression on A_ij with `also: Theta_ij`, design 4.3) is that box's derived check in assumptions.yaml.
- claim `R46/degree` skip: The statement of the box Degree-screened; tested by that box's derived check (`also: d_deg`).
- assumption `I5` todo: The check is that the cross-mate covariance matrix of (alleles, g, e, y) is rank one, Cov[w_m, y_m] Cov[y_p, z_p] rho_y / V_Y. Missing: the registered function rank_one_fit of design section 3.7.
- claim `eq:x-from-D` todo: A statement about pairs of sites (k, l): design 5.8 does not lower it to a site-pair request. Its diagonal (k = l) is Var[x_ik] = 2 (p_k q_k + D_k/k), and its effect-weighted sum over l is the step behind eq:gamma-from-D and eq:VA-from-gamma, which are checked.
- claim `fig:am-pair` skip: A path diagram (the traced chain is drawn in the figure file, not the .tex); its content is eq:leg-rule and Results 1 and 2 (R52, R52/leg, R53, R53/environments).
- claim `R52` todo: A statement about pairs of sites across two individuals: design 5.8 does not lower it to a site-pair request, and psgs has no cross-individual site-pair statistic. Its parts are checked elsewhere: the leg Cov[x^(u)_mk, y_m] = p_k q_k beta_k by R52/leg, and the sum over k, l weighted by beta_k beta_l (Cov[g_m, g_p] = rho_y (V_A^(0))^2 / V_Y^(0)) by eq:rhog-t at t = 0 (R54/variant-sum, which checked it before, went with its text at 4bfcd8a).
- claim `fig:am-offspring` skip: A path diagram (sidewaysfigure); its content is eq:seg-var-allele at t = 0 (the self-loops 1/2 p_k q_k), eq:D-gen1-gametic, eq:D-gen1 and the four-chain derivation (R68-R70), checked by those claims.
- claim `fig:am-reduced` skip: A path diagram (sidewaysfigure); its content is eq:D-gen1, eq:D-gen1-gametic and eq:D-nongametic-recursion at t = 1 (the co-path weight rho_y / V_Y^(1)), checked by those claims (R74). Provisional (V19).
- claim `eq:D-nongametic-recursion` todo: A statement about pairs of sites (k, l): design 5.8 does not lower it to a site-pair request. Its effect-weighted sum over l is eq:gamma-part-across (first line), which is checked, and at t = 0 it is eq:D-gen1.
- claim `eq:D-gametic-recursion` todo: A statement about pairs of sites (k != l): design 5.8 does not lower it to a site-pair request. Its effect-weighted sum over l is eq:gamma-part-same, which is checked. Clash 12: its i is the generation-t parent, not the offspring.
- claim `eq:gamma-split` skip: eq:gamma-from-D at t + 1 times p_k q_k, split into its two sums; the two sums are eq:gamma-part-across and eq:gamma-part-same. Provisional (V19).
- claim `eq:gamma-eq-quadratic` skip: The steps to the quadratic whose root is eq:gamma-eq; its content is checked through eq:gamma-eq.
- claim `R87` todo: M_e = M when all variants explain the same share of the additive variance: true by eq:Me-def, but checking it needs a scenario whose standardized effects all have one magnitude, which no scenario here has. "Ours is smaller by a factor of three" than O'Connor et al.'s M_e is a literature claim, not checkable here (Q5).
- claim `eq:rhog-quadratic` skip: The quadratic whose root is eq:rhog-eq; its content is checked through eq:rhog-eq.
- claim `eq:ram` skip: pathMgr's own identity (enumerated chains against the matrix form); matrices are outside the LaTeX subset and there is nothing for psgs to measure.
- claim `eq:ram-trace` skip: As eq:ram (pathMgr's tracing form of the same identity).

## Results

485 results.

| method | holds | by_construction | violated | inconclusive | error | not_run | not_applicable | total |
|---|---|---|---|---|---|---|---|---|
| spec | 89 | 24 | 17 |  |  |  |  | 130 |
| simulation | 113 |  | 27 | 159 | 2 |  | 2 | 303 |
| pedigree |  |  |  |  |  | 13 |  | 13 |
| self | 26 |  |  |  |  |  |  | 26 |
| symbolic | 10 |  |  |  |  |  | 3 | 13 |
| all | 238 | 24 | 44 | 159 | 2 | 13 | 5 | 485 |

## Discrepancies (0)

none

## Unexpected violations (0)

none

## Structural verdict and measurement disagree (0)

none

## Checks that cannot fail (vacuous) (6)

- `Constant-fitness` [derived, simulation, =, Random mating (rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)
- `Constant-fitness` [derived, simulation, =, Random mating (rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)
- `Constant-fitness` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)
- `Constant-fitness` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)
- `I15` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)
- `I15` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: holds (vacuous: the two sides are equal to rounding in every replicate and label (the deviation is zero with no spread), so in this scenario the check cannot fail)

## Inconclusive (159)

- `GE-indep-within` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 18 replicates (have 6)
- `GE-indep-within` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 33 replicates (have 6)
- `GE-indep-within` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 68 replicates (have 6)
- `GE-indep-within` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 433 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 9 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 11 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 9 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 9 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 27 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 27 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 9 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 19 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 19 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Assortative mating: relatives (relatives_am)]: inconclusive, needs 405 replicates (have 6)
- `GE-indep-across` [derived, simulation, =, Assortative mating: relatives (UK matching presets) (relatives_am_uk)]: inconclusive, needs 12 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 20 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 2857 replicates (have 6)
- `Env-indep` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 68 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 14 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 42 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 36 replicates (have 6)
- `Env-indep` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 25 replicates (have 6)
- `Env-indep` [derived, simulation, =, Assortative mating: relatives (relatives_am)]: inconclusive, needs 23 replicates (have 6)
- `Env-indep` [derived, simulation, =, Assortative mating: relatives (UK matching presets) (relatives_am_uk)]: inconclusive, needs 46 replicates (have 6)
- `Effects-first-moment-zero` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 122 replicates (have 6)
- `Effects-first-moment-zero` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 636 replicates (have 6)
- `Effects-first-moment-zero` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 418 replicates (have 6)
- `Effects-first-moment-zero` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 351 replicates (have 6)
- `R11` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 7 replicates (have 6)
- `R11` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 7 replicates (have 6)
- `eq:inbreeding-hat/realized` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 4689 replicates (have 6)
- `eq:founder-resid-var` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 614695 replicates (have 6)
- `Constant-fitness` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 7 replicates (have 6)
- `Constant-fitness` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 7 replicates (have 6)
- `Constant-fitness` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 13 replicates (have 6)
- `Constant-fitness` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 7 replicates (have 6)
- `Random-mating` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 7 replicates (have 6)
- `Random-mating` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 26 replicates (have 6)
- `Random-mating` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 19 replicates (have 6)
- `Random-mating` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 13 replicates (have 6)
- `Random-mating` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 27 replicates (have 6)
- `R32` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 9050 replicates (have 6)
- `R29/ibd` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 4575838 replicates (have 6)
- `R29` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 4575838 replicates (have 6)
- `R30` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 17 replicates (have 6)
- `R33` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 107 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 21 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 26 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 31 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 55 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 154 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 38 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 48 replicates (have 6)
- `GE-joint-indep-within` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 96 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 14 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 27 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 16 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 28 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 20 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 13 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 13 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 13 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 16 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 11 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 16 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 27 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 15 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 18 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 12 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 21 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 18 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 13 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 29 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 28 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating: relatives (relatives_am)]: inconclusive, needs 23 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating: relatives (relatives_am)]: inconclusive, needs 112 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating: relatives (UK matching presets) (relatives_am_uk)]: inconclusive, needs 18 replicates (have 6)
- `GE-joint-indep-across` [derived, simulation, =, Assortative mating: relatives (UK matching presets) (relatives_am_uk)]: inconclusive, needs 19 replicates (have 6)
- `eq:cov-geno-effects` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 11 replicates (have 6)
- `Effects-second-moment-var-constant` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 24 replicates (have 6)
- `Effects-second-moment-var-constant` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `Effects-second-moment-var-constant` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 58 replicates (have 6)
- `Effects-second-moment-var-constant` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 115 replicates (have 6)
- `Effects-second-moment-covar` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 8 replicates (have 6)
- `Effects-alpha-minus-one` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 24 replicates (have 6)
- `Effects-alpha-minus-one` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `Effects-alpha-minus-one` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 58 replicates (have 6)
- `Effects-alpha-minus-one` [derived, simulation, =, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 115 replicates (have 6)
- `R37` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 38 replicates (have 6)
- `R39` [derived, simulation, !=, Random mating (rm)]: inconclusive, needs 2857 replicates (have 6)
- `R40/cv` [derived, simulation, ≈, Random mating (rm)]: inconclusive, needs 76 replicates (have 6)
- `eq:cov-geno-va` [derived, simulation, ≈, Random mating: relatives (relatives_rm)]: inconclusive, needs 167 replicates (have 6)
- `eq:cov-geno-va/sigma2` [derived, simulation, =, Random mating: relatives (relatives_rm)]: inconclusive, needs 235 replicates (have 6)
- `eq:cov-grm` [derived, simulation, ≈, Random mating: relatives (relatives_rm)]: inconclusive, needs 167 replicates (have 6)
- `Kinship-screened` [derived, simulation, ≈, Random mating on 50 sites (kinship screening) (screening_rm_uk)]: inconclusive, needs 223 replicates (have 20)
- `eq:cov-kinship` [derived, simulation, ≈, Random mating: relatives (relatives_rm)]: inconclusive, needs 170 replicates (have 6)
- `eq:cov-kinship` [derived, simulation, ≈, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 6604 replicates (have 6)
- `Degree-screened` [derived, simulation, ≈, Random mating on 50 sites (kinship screening) (screening_rm_uk)]: inconclusive, needs 292 replicates (have 20)
- `eq:cov-degree` [derived, simulation, ≈, Random mating: relatives (relatives_rm)]: inconclusive, needs 140 replicates (have 6)
- `eq:cov-degree` [derived, simulation, ≈, Random mating: relatives (UK matching presets) (relatives_rm_uk)]: inconclusive, needs 1136 replicates (have 6)
- `Primary-AM` [derived, simulation, !=, Random mating (rm)]: inconclusive, needs 41 replicates (have 6)
- `R48` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 59 replicates (have 6)
- `I6` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 8 replicates (have 6)
- `I6` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `eq:VA-from-gamma` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 11 replicates (have 6)
- `R59` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 12 replicates (have 6)
- `eq:hsq-t/VY` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 12 replicates (have 6)
- `eq:rhog-t` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 401 replicates (have 6)
- `Founder-equilibrium` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 8 replicates (have 6)
- `Founder-equilibrium` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 14 replicates (have 6)
- `eq:D-gen0` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 26 replicates (have 6)
- `eq:D-gen0/nongametic` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 11 replicates (have 6)
- `R66` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 11 replicates (have 6)
- `R67` [derived, simulation, =, Random mating (rm)]: inconclusive, needs 11 replicates (have 6)
- `eq:leg-rule` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 18 replicates (have 6)
- `R52/leg` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 13 replicates (have 6)
- `R53` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 93 replicates (have 6)
- `R53/environments` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 7022 replicates (have 6)
- `eq:D-gen1-gametic` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 17 replicates (have 6)
- `eq:D-gen1` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 1771 replicates (have 6)
- `eq:D-gen1/rhog` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 1450 replicates (have 6)
- `eq:gamma-gen1` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 12 replicates (have 6)
- `tab:am-relatives-gen1/genotype-pairs-self` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 360 replicates (have 6)
- `tab:am-relatives-gen1/genotype-pairs-full_siblings` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 18903 replicates (have 6)
- `tab:am-relatives-gen1/genotype-pairs-parent_offspring` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 527 replicates (have 6)
- `tab:am-relatives-gen1/genetic-self` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 8 replicates (have 6)
- `tab:am-relatives-gen1/genetic-full_siblings` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 25 replicates (have 6)
- `tab:am-relatives-gen1/genetic-parent_offspring` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `tab:am-relatives-gen1/phenotype-full_siblings` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 1953 replicates (have 6)
- `tab:am-relatives-gen1/phenotype-parent_offspring` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 68 replicates (have 6)
- `R73` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 84 replicates (have 6)
- `R73/e-g` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 162 replicates (have 6)
- `R77` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 58 replicates (have 6)
- `eq:gamma-part-across` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 12 replicates (have 6)
- `eq:gamma-part-same` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 14 replicates (have 6)
- `eq:gamma-closed` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 8 replicates (have 6)
- `tab:am-recursion/V_A` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 8 replicates (have 6)
- `tab:am-recursion/rho_g` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 248 replicates (have 6)
- `eq:gamma-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 361 replicates (have 6)
- `eq:gamma-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 936 replicates (have 6)
- `eq:gamma-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 1573 replicates (have 6)
- `eq:gamma-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 29 replicates (have 6)
- `eq:gamma-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 7 replicates (have 6)
- `Large-Me` [sensitivity, simulation, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 33 replicates (have 4)
- `Moderate-AM` [sensitivity, simulation, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10141 replicates (have 4)
- `eq:VA-eq-exact` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 6658 replicates (have 6)
- `eq:VA-eq-exact` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 72 replicates (have 6)
- `R90` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 18 replicates (have 6)
- `eq:VA-eq-drag` [derived, simulation, ≈, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 15 replicates (have 6)
- `VA-inflation` [derived, simulation, >, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 18 replicates (have 6)
- `eq:D-eq-gametic` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 242 replicates (have 6)
- `eq:D-eq-gametic` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 39 replicates (have 6)
- `eq:D-eq-gametic` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 68 replicates (have 6)
- `eq:D-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 263 replicates (have 6)
- `eq:D-eq` [derived, simulation, ≈, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 8 replicates (have 6)
- `eq:covx-eq` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 71157 replicates (have 6)
- `eq:covx-eq` [derived, simulation, ≈, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 10 replicates (have 6)
- `fig:path-diagram-example` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: inconclusive, needs 47 replicates (have 6)

## Errors (2)

- `Founder-equilibrium` [derived, simulation, =, Random mating (rm)]: error (the two sides share no label of 'site_pair' in every replicate)
- `Founder-equilibrium` [derived, simulation, =, Assortative mating from random mating (am_from_rm)]: error (the two sides share no label of 'site_pair' in every replicate)

## Conventions in use

- M: all_sites
- V_A0: genic
- approx_after_approximation: approx
- breaks: revokes
- constant_freq: realized
- document_time: founders
- environmental_value: remainder
- expectation: within_population
- genetic_value: own_genotype
- independence: first_moments
- p_k: reference_frequency
- random_mating: sex_stratified
- rho_y: measured
- section3_expectation: within_population
- well_behaved_scope: document
- tolerances: approx=rel=0.05, exact=rel=0.02, z=3, zero=abs=0.01
- note `Additive-phenotype`: g is the genetic value of the individual's own genotype, which may include dominance and gene-by-gene interaction, and e = y - g includes indirect genetic effects (D-0038). Only gene-by-environment interaction and a non-identity link violate y = g + e.
- note `Env-indep`: Revoked for mate pairs (D-0034), provisionally (V18): at 4bfcd8a the sentence that said assortative mating breaks it is gone, and the entry anchors the revocation at the sentence that still states the mates' environmental covariance. The user indicated that the mates' ancestors are likely meant too, which the entry does not yet say. D-0057 keeps the revocation provisional: the author believes cross-individual independence fails for mates, lineal relatives, mates of lineal relatives and so on, and may later state it as an approximation that is broken for mates and parent-offspring pairs, after the accumulation under assortative mating is shown.
- note `Founder-equilibrium`: psgs's founders are drawn independently per site and per allele, on an unlinked genome, so they are in Hardy-Weinberg and linkage equilibrium by construction (founders.in_equilibrium, genome.is_unlinked). Under the decided reading V16 (D-0057) the document's t = 0 is that founder generation, with assortment from the first mating; the derived checks at t = 0 measure the remaining finite-sample disequilibrium.
- note `Random-mates-unrelated`: Justified by Large-Ne and Random-mating, it shows that Random-mating suffices for Unrelated-mates (approximately); Unrelated-mates itself holds for the whole document, including under assortative mating, where this approximation is not relevant (D-0033).
- note `Random-mating`: Random mating and random mating between the sexes (pairing females with males) are treated as equivalent (D-0035): the box holds for a simulation that pairs females with males at random. Under monogamy the pairing probability is then 1 / (number of the opposite sex), not (|M| - 1)^{-1} as the box states (design V4).
