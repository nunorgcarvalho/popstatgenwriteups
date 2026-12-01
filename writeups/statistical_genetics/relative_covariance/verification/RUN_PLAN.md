# Full-profile run plan (W4): relative_covariance.tex verification

Status: draft for the user's approval. Nothing here was submitted to Slurm.

Sources (frozen): popstatgensim `integration` at `d03c7d4`, this directory at `dd05453`, pathMgr at
`dc500eb`. Everything was planned and timed locally in one interactive allocation on `short`
(4 cores, 32 GB), one single-threaded process per run, up to five runs at a time. Timings are
therefore slightly inflated by shared cores and memory bandwidth (rough guess: up to 20 to 30%).
Large outputs: `/n/scratch/users/n/nur479/w080636/out/` (requirements, node graph, per-request logs).

## 1. What the full profile contains

`check compile` succeeds and `check plan --profile full` writes **744 studies** (the toy profile
has the same 744 studies; a profile changes sizes, never structure). Distinct nodes (content
addressed, the way `NodeRunner` and simmgr identify them): **1608**.

| node kind | count | simmgr packing |
|---|---|---|
| population | 144 (120 base, 24 founder redraws) | one per job |
| traits | 720 | group |
| measure | 744 | group |
| cohort, records, estimate, export | 0 | |

Retention (`keep_genotypes`): `all` for 732 studies; **3** for the 12 relatives_am and
relatives_am_uk studies (12 generations, only the last three kept). Dense store everywhere.

| scenario | studies | what they are | pop. nodes | traits nodes | measure nodes | requests per measure node |
|---|---|---|---|---|---|---|
| rm | 694 | 6 primary populations (N 20000, 2000 sites, 4 generations + founders); on each 99 trait redraws (594) and 4 founder redraws (24); a Large-Ne sweep over founder count 25, 50, 100, 250, 1000, 5000, 20000, 10 populations each (70 studies; the six 20000 ones share their population with the primary lineages) | 94 base + 24 redraws | 688 | 694 | 136 (primary), 3 (trait redraw), 4 (founder redraw), 14 (sweep) |
| am_from_rm | 6 | N 20000, 2000 sites, 20 generations of assortative mating | 6 | 0 | 6 | 178 |
| relatives_rm | 6 | N 20000, 1000 sites, 12 generations | 6 | 6 | 6 | 61 |
| relatives_rm_uk | 6 | as above, UK partner and offspring presets | 6 | 6 | 6 | 55 |
| relatives_am | 6 | 12 generations, assortative from generation 2; keep 3 | 6 | 0 | 6 | 13 |
| relatives_am_uk | 6 | as relatives_am with the UK presets; keep 3 | 6 | 0 | 6 | 13 |
| screening_rm_uk | 20 | N 20000, 50 sites, 4 generations | 20 | 20 | 20 | 7 |

(`rm_linked` is not in the plan: no claim uses it.) Population artifacts measured on disk:
rm 100 MB, am_from_rm 428 MB, relatives_rm 135 MB, relatives_am 50 MB, screening 7 MB; the whole
run needs roughly 10 GB of node artifacts plus the small traits and record outputs.

## 2. Cost per node kind

"Measured" = run at full size (N 20000) here. "Scaled" = run at N = 2500 with the full site
count and generations, multiplied by the ratio observed on the requests that were measured at
both sizes (see below). Peak memory is the process high-water mark (VmHWM).

| node kind (scenario) | wall time | peak memory | how obtained |
|---|---|---|---|
| population, rm base (2000 sites, 5 gen.) | 5 to 7 s | 0.7 GB | measured |
| population, founder redraw (rm) | 2.8 s | 1.2 GB | measured |
| population, am_from_rm (21 gen.) | 31 to 42 s | 2.3 GB | measured |
| population, relatives_rm / _uk (13 gen., 1000 sites) | 4 s | 0.8 GB | measured |
| population, relatives_am / _uk (keep 3) | 11 to 13 s | 0.5 GB | measured |
| population, screening (50 sites) | 0.9 s | 0.2 GB | measured |
| traits, rm | 3 to 4 s | 0.9 GB | measured |
| measure, rm trait-redraw study (3 requests) | 80 s | 0.9 GB | measured (2 nodes) |
| measure, rm founder-redraw study (4 requests) | about 100 s | 1.2 GB | measured partly (population 2.8 s; request time taken from trait-level nodes) |
| measure, rm sweep, N 20000 / 5000 / 1000 (14 requests) | 151 s / 44 s / 6.6 s | 1.6 / 1.2 / 0.6 GB | measured |
| measure, rm primary (136 requests) | about 2.05 h (7400 s) | 1.2 to 1.9 GB | 74 of 136 requests measured at 20000 (5207 s); the other 62 scaled by 8.8 from N = 2500 (252 s) |
| measure, am_from_rm (178 requests) | about 1.25 h (4400 s) for the 176 requests that run | 3.5 GB | measured (two passes, see 2.1); 2 requests do not fit, see section 4 |
| measure, relatives_rm (61 requests) | about 2.2 h (8000 s), excluding the one request that does not fit | about 20 GB | 10 requests measured (1342 s), 60 at N = 2500 (838 s, peak 2.6 GB) scaled by about 9.5 |
| measure, relatives_rm_uk (55 requests) | about 3 h (estimate) | 6 GB measured for the heaviest feasible request, about 20 GB expected | measured 5 requests (702 s, including the 639 s MRCA request at 5.9 GB) plus N = 2500 pass scaled; three requests do not fit |
| measure, relatives_am (13 requests) | 6.1 min (368 s) | 1.0 GB | measured |
| measure, relatives_am_uk (13 requests) | 4.9 min (295 s) | 1.0 GB | measured |
| measure, screening (7 requests) | 57 s | 0.76 GB | measured (`/usr/bin/time -v`) |

2.1 Details worth knowing.

- Time per request is very uneven. The expensive ones are the per-site IBD-state requests
  (`p * q * Theta_uv`, `Theta_hat_uv`, `Theta_uv ~ Theta_hat_uv`, over close-family pairs, by
  site): 800 to 1650 s each at N = 20000 in rm and relatives_rm (about 55 to 140 s at N = 2500,
  ratio 6 to 18), and a few `x_m`, `h_m` by-site requests in am_from_rm (up to 540 s). Everything
  else is seconds to a minute.
- Scaling from N = 2500 to 20000: over the 74 rm requests measured at both sizes the total
  ratio was 8.8 (median per request 5.9), so cost is close to linear in N. The relatives_rm
  per-site IBD requests ratio about 10.
- The first attempt at a full-size relatives_rm lineage was killed by the cgroup at 29.4 GB
  after 20 min: that is the kinship problem of section 4, not a normal cost.
- Measurements of one lineage per scenario were run in pieces (a process that hit its
  address-space limit keeps its heap, so later requests failed instantly; those were discarded
  and the requests re-run in fresh processes).

## 3. Projection

CPU time, single-threaded, all nodes feasible as written (the six section 4 requests excluded):

| part | nodes | per node | total CPU hours |
|---|---|---|---|
| rm primary measure | 6 | 2.05 h | 12.3 |
| rm trait-redraw (traits node + measure) | 594 | 85 s | 14.0 |
| rm founder-redraw (population + measure) | 24 | about 105 s | 0.7 |
| rm sweep + the 144 populations and 720 traits nodes (populations 0.5 h, rest of traits 0.2 h) | | | 1.3 |
| am_from_rm | 6 | 1.25 h | 7.5 |
| relatives_rm | 6 | 2.2 h | 13.2 |
| relatives_rm_uk (estimate) | 6 | 3 h | 18 |
| relatives_am + relatives_am_uk | 12 | 5 to 6 min | 1.1 |
| screening_rm_uk | 20 | 1 min | 0.3 |
| **total** | | | **about 68 CPU hours** (range 55 to 85) |

The wall clock is set by the longest single job, about 3 to 4 hours (relatives_rm_uk measure),
since a measure node cannot be split across jobs. With full parallelism the whole run finishes
within roughly 6 hours after the three waves are chained; with limited cluster share, 70 CPU
hours is small.

Peak memory per job: at most about 2 GB for everything except relatives_rm and relatives_rm_uk
measure nodes (about 20 GB each as the requests stand; request 32 GB), and am_from_rm (3.5 GB;
request 6 GB).

## 4. What will not fit as written

Six requests (3 scenarios) cannot run at full size. All use the pedigree kinship recursion
(`Pedigree.kinship`, `Theta_hat`, `d_deg` through it) which traces distinct ancestor pairs back
to the founders: memory and time grow as about N x 4^G (30 to 36 bytes per pair term, measured
at N = 2000: 0.2 GB at 4 generations, 0.5 GB at 6, 4.2 GB at 8; for the UK close-family
requests 0.8 GB at 4, 7.8 GB at 6, over 9 GB at 8). At N = 20000 and 12 generations this is
terabytes; the biggest nodes here have 257 GB. Observed at full size: killed or refused beyond
10 to 16 GB after 1 to 5 minutes.

| scenario | request (stat over pairs) | note |
|---|---|---|
| relatives_rm | `mean(Theta_hat; pairs=mates, members=parents)` | 12 generations |
| relatives_rm_uk | the same `mean(Theta_hat; mates)`; `max(abs(d_deg - (-log2(Theta_hat) - 1)))` over self, relatives; `slope(Theta ~ Theta_hat; close_family)` | fail also at N = 2500 above 12 GB |
| am_from_rm | the same `mean(Theta_hat; mates)`; `fraction(max_mrcas_violated > 0)` over relatives | 20 generations |

Also close to the edge, but feasible: relatives_rm `slope(y_i y_j ~ 2^(-d_deg))` hit a 10 GB
limit after 100 s at N = 20000 (the whole N = 2500 job peaks at 2.6 GB, so expect about 20 GB),
and relatives_rm_uk `fraction(max_mrcas_violated > 0)` ran in 639 s at 5.9 GB at N = 20000
(an N = 2000, 6-generation test of the same request used 7.8 GB; the memory is not simply
N x 4^G, allow 32 GB).

Options, for the user to choose (none is implemented; psgs is frozen):
1. Run these six requests only at a reduced size (N = 2000, at most 6 to 7 generations, a
   few GB) as a separate small scenario, and accept that the full-size report carries them at
   that size. This needs no code change, but the sheet must carry a second scenario.
2. Ask the popstatgensim side for a bounded version (a `base_generation` for the kinship
   recursion, or an ancestor-depth cap), then run at full size. The claims are about kinship of
   close relatives and mates, so a base a few generations back is defensible, but that is a
   change to what is measured.
3. Drop them from the full profile and keep their toy verdicts.

Two further blockers on the route to simmgr:

- `SimmgrExecutor.sheet` refuses 624 of the 744 studies (all rm trait and founder redraw
  studies): the completed spec carries `redraw_traits`, which is not among the study keys the
  sheet may override (`checks/executors.py` `_STUDY_KEYS`). The other 120 studies (every other
  scenario, and the rm primary and sweep studies) build a sheet. Needs a one-line fix in psgs
  (carry `redraw_traits` or let simmgr's `complete` rederive it) before submission.
- The tool's `measure` features are only `n_requests`, so simmgr cannot learn that a 136-request
  rm node is 2 GB and a 61-request relatives_rm node is 20 GB: resources must be set by hand
  (below) or the scenarios planned separately.

## 5. Proposed Slurm packing (through simmgr v2)

Everything fits the `short` partition (12 h, up to 257 GB per node, one node per job). The
`medium` partition is not needed. simmgr's `max_job_time_minutes` stays 720, `max_ram_gb` 128 is
enough once the section 4 requests are out. Use `--chain` so the waves are submitted together
with `afterany` dependencies; the packer buckets by predicted RAM and CPUs, so give each
scenario its own sheet (`SimmgrExecutor.write_sheet` on the scenario's studies) and plan each
with its own `resources.kinds` values via `--sheet`.

| wave | array | tasks | per task | RAM | time limit |
|---|---|---|---|---|---|
| 0 | populations, all scenarios (one per job) | 120 | 5 s to 45 s | 8 GB (am_from_rm), 2 GB otherwise | 10 min (am_from_rm 20 min) |
| 1 | founder redraw populations | 24 | 3 s | 3 GB | 10 min |
| 1 | traits nodes, all scenarios (group, 60 per task) | about 13 | 4 min | 2 GB | 15 min |
| 2 | rm primary measure | 6 | 2.05 h | 4 GB | 3.5 h |
| 2 | rm trait and founder redraw measure (group, about 40 per task) | about 16 | 1 h to 1.2 h | 2 GB | 2 h |
| 2 | rm sweep measure (group by size) | about 4 | 10 to 15 min | 3 GB | 30 min |
| 2 | am_from_rm measure | 6 | 1.25 h | 6 GB | 2.5 h |
| 2 | relatives_rm measure | 6 | 2.2 h | 32 GB | 4 h |
| 2 | relatives_rm_uk measure | 6 | 3 h | 32 GB | 5 h |
| 2 | relatives_am and _am_uk measure | 12 (or 2 groups of 6) | 5 to 6 min each | 2 GB | 20 min |
| 2 | screening measure (group of 10) | 2 | 10 min | 2 GB | 30 min |

That is about 11 array jobs and 210 array tasks; per-task caps stay below the 12-hour limit
with margin (largest request 5 h). The time limits include the 1.25 safety factor on the
estimates; the relatives_rm and relatives_rm_uk times are scaled, so a pilot is advisable:
submit one replicate of each scenario first (about 2 h to 3 h of wall clock, 12 jobs) and let
simmgr's resource assessment compare predictions with `sacct` before releasing the rest.

Suggested order if the user wants to limit risk: (1) screening and relatives_am (done in under
30 min of wall clock, cheap, 3 GB at most), (2) one replicate each of am_from_rm, rm primary and
relatives_rm, (3) the rest.

## 6. Claims likely to stay inconclusive at full size

At toy size 171 simulation results are `inconclusive`, with a `replicates_needed` each (the
replicates the judge's standard-error rule would require; the full profile keeps the same
replicate counts: 6 populations per scenario, 20 for screening, 100 trait redraws and 5 founder
redraws in rm). Larger populations reduce the within-replicate noise but not the spread across
replicates caused by effect draws or by the small number of populations, so `replicates_needed`
cannot be extrapolated exactly. As a rough bound, assume it falls in proportion to the number
of individuals (a conservative bound: 20x for rm, 10x for the others), or to individuals times
sites (an optimistic bound: 200x rm and am_from_rm, 33x relatives, 10x screening), and compare
with the replicates the full profile has:

| scenario | inconclusive at toy | stay inconclusive (conservative) | stay inconclusive (optimistic) |
|---|---|---|---|
| rm | 43 | 29 | 13 |
| am_from_rm | 59 | 47 | 21 |
| relatives_rm | 32 | 27 | 23 |
| relatives_rm_uk | 26 | 22 | 20 |
| relatives_am | 4 | 4 | 4 |
| relatives_am_uk | 5 | 5 | 5 |
| screening_rm_uk | 2 | 2 | 2 |
| **total** | 171 | **136** | **88** |

So at least about half, and probably most, of the inconclusive verdicts stay so at 6 replicates.
The ones that need far more replicates in any case (largest `replicates_needed` at toy, which
no size factor of 10 to 200 brings under 6):

- am_from_rm: `eq:D-gen1-gametic` (210000), `R53/environments` (82000), `R52/leg` (31000),
  `eq:rhog-t` (20000), `tab:am-recursion/rho_g` (14000), `I6` (12000),
  `GE-joint-indep-within` (7200), `Effects-first-moment-zero` (7100),
  `eq:gamma-part-same` (4900), `GE-indep-within` (4200).
- relatives_rm: `R33/covariance` (183000), `Random-mating` (136000),
  `GE-joint-indep-across` (51000), `GE-indep-within` (46000), `R33` (10500),
  `Constant-fitness` (10500), `Effects-second-moment-var-constant` and
  `Effects-alpha-minus-one` (5200), `GE-joint-indep-within` (1900), `eq:cov-kinship` (1600).
- relatives_rm_uk: `Random-mating` (24000), `GE-joint-indep-across` (16000), `Env-indep`
  (13000), `eq:cov-degree` (8100), `GE-joint-indep-within` (5900), `GE-indep-across` (5700).
- rm: `GE-joint-indep-within` (669000), `GE-indep-within` (50000),
  `GE-joint-indep-across` (41000), `Env-indep` (9400), `Effects-first-moment-zero` (6700),
  `Founder-equilibrium` (4000).
- relatives_am, relatives_am_uk: `GE-indep-across`, `Env-indep`, `GE-joint-indep-across`.
- screening_rm_uk: `Degree-screened` (22500), `Kinship-screened` (3500).

Most of these are the assumption entries about independence (GE, Env, Effects moments), whose
tolerance is tight compared with the noise from effect draws, which does not shrink with N. For
those the realistic remedy is more replicates (the replicate counts are in
`scenarios.yaml`, not in the profile) or a wider tolerance, not larger populations. The
claims whose toy `replicates_needed` is below about 6 times the size factor (roughly 60 to 1200, depending on the scenario) would plausibly resolve.

The six requests of section 4 also leave their claims without a full-size verdict unless one
of the three options is taken.

## 7. Open points for the user

1. Choose the option for the six kinship requests (section 4).
2. Approve the ordering and the pilot in section 5; then a one-line psgs fix (carry
   `redraw_traits`) is needed before a sheet can be written for rm.
3. Whether to add replicates for the independence-type assumptions (section 6) before running,
   at the cost of 2 to 3 CPU hours per extra population of a relatives scenario (about 2 h for rm, 1.25 h for am_from_rm).
