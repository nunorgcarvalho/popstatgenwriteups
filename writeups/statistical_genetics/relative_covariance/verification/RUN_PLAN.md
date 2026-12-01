# Full-profile run plan (W4): relative_covariance.tex verification

Status: draft for the user's approval; a pilot is prepared (section 5, `pilot/`). Nothing here was submitted to Slurm.

Sources (frozen copies): popstatgensim `integration` at `32975c7` (bounded kinship, sheet keys), this directory at
`c7496cc`, pathMgr at `dc500eb`, simmgr `v2` at `ce9133d`. Timings of the previous run (task-20261201-080636) were made
at popstatgensim `d03c7d4`; where nothing relevant changed they are reused. Everything was timed locally in one
interactive allocation on `short` (4 cores, 32 GB), one single-threaded process per run (timings may be inflated
20 to 30% by sharing). Large outputs: scratch `w080636/out/` (previous run) and `w121001/out/` (this one).

## 1. What the full profile contains

`check compile` succeeds and `check plan --profile full` writes **780 studies**. Distinct nodes (content addressed, the way
simmgr identifies them): **1676** (176 population, 720 traits, 780 measure; no cohort, records, estimate or export nodes). All
780 studies expand through simmgr v2 (`expand_sheet` of `SimmgrExecutor.sheet`, 2 min 48 s). All sweeps are on: Large-Ne (rm),
Large-Me and Moderate-AM (am_from_rm).

| scenario | studies | what they are | pop. nodes | traits nodes | measure nodes | requests per measure node |
|---|---|---|---|---|---|---|
| rm | 694 | 6 primary populations (N 20000, 2000 sites, 4 generations + founders); on each 99 trait redraws (594) and 4 founder redraws (24); Large-Ne sweep over founder count 25 to 20000, 10 populations per value (70 studies) | 94 | 688 | 694 | 136 (primary), 3 (trait redraw), 4 (founder redraw), 14 (sweep) |
| am_from_rm | 42 | 6 primary populations (N 20000, 2000 sites, 20 assortative generations, equilibrium window); sweeps Large-Me (20, 50, 100, 200, 2000 sites) and Moderate-AM (r 0.2, 0.5, 0.8, 0.95), 4 populations per value (36 studies, keep 9 generations) | 38 | 0 | 42 | 199 (primary), 8 (sweep) |
| relatives_rm | 6 | N 20000, 1000 sites, 12 generations | 6 | 6 | 6 | 61 |
| relatives_rm_uk | 6 | as above, UK partner and offspring presets | 6 | 6 | 6 | 58 |
| relatives_am | 6 | 12 generations, assortative from generation 2; keep 3 | 6 | 0 | 6 | 13 |
| relatives_am_uk | 6 | as relatives_am with the UK presets; keep 3 | 6 | 0 | 6 | 13 |
| screening_rm_uk | 20 | N 20000, 50 sites, 4 generations | 20 | 20 | 20 | 7 |

Retention (`keep_genotypes`): `all` for 722 studies, 9 generations for the 36 am_from_rm sweep studies, 3 for the 12
relatives_am studies. Dense store everywhere. (`rm_linked` is not in the plan: no claim uses it.) Node artifacts measured on disk
before: rm 100 MB, am_from_rm 428 MB, relatives_rm 135 MB, relatives_am 50 MB, screening 7 MB; the whole run needs roughly
10 GB of artifacts.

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
| measure, am_from_rm (199 requests, equilibrium window on, 20 assortative generations) | estimate 1.25 h to 3.75 h (the 1.25 h was measured before the window and the kinship fix; up to 2.5 h more for mates kinship over 20 generations) | about 3.5 GB measured earlier; allocate 8 GB | NOT re-measured locally (see 2.2); the pilot measures it |
| measure, relatives_rm (61 requests, kinship now bounded) | about 1.5 to 2.5 h: stopped after 56 min with 34 of 61 requests done (2576 s of request time, two per-site IBD requests of 923 s and 1050 s among them; at least two more per-site requests, about 15 to 20 min each, were still to come) | **1.95 GB peak** (`/usr/bin/time -v`, full size; the old estimate was 20 GB) | measured partly, full size, one process |
| measure, relatives_rm_uk (58 requests, kinship now bounded) | estimate about 3 h (previous estimate; its d_deg check, about 40 min, and the mates and MRCA requests are now bounded) | expected a few GB; allocate 16 GB | NOT re-measured locally; the pilot measures it |
| measure, relatives_am (13 requests) | 6.1 min (368 s) | 1.0 GB | measured |
| measure, relatives_am_uk (13 requests) | 4.9 min (295 s) | 1.0 GB | measured |
| measure, screening (7 requests) | 57 s | 0.76 GB | measured (`/usr/bin/time -v`) |

2.2 What was re-measured on 2026-12-01 (popstatgensim 32975c7, one process, `/usr/bin/time -v`, 4-core shared node).
Only relatives_rm was run at full size: population 5.3 s, traits 5.2 s, then the 61 requests. After 56 min
it had finished 34 requests (peak RSS 1.95 GB; peak per-request 1.65 GB) and was stopped, on the coordinator's
instruction, to save the allocation: the remaining requests are dominated by per-site IBD-state requests
(`slope` and `mean` of `x_u x_v` and `p q Theta_uv` over close family, by site), 15 to 20 min each. Requests that
used to blow the memory are now cheap: `mean(Theta_hat; mates, parents)` 24.5 s, `slope(y_i y_j ~ 2^(-d_deg))` 2.5 s
(it was killed at 10 GB before). relatives_rm_uk and am_from_rm were not run locally; the Slurm pilot measures them in
parallel (`pilot/README.md`). The figures for those two rows are therefore estimates, and the allocations
(16 GB and 8 GB, 8 h) carry a large margin.

2.1 Details worth knowing.

- Time per request is very uneven. The expensive ones are the per-site IBD-state requests
  (`p * q * Theta_uv`, `Theta_hat_uv`, `Theta_uv ~ Theta_hat_uv`, over close-family pairs, by
  site): 800 to 1650 s each at N = 20000 in rm and relatives_rm (about 55 to 140 s at N = 2500,
  ratio 6 to 18), and a few `x_m`, `h_m` by-site requests in am_from_rm (up to 540 s). Everything
  else is seconds to a minute.
- Scaling from N = 2500 to 20000: over the 74 rm requests measured at both sizes the total
  ratio was 8.8 (median per request 5.9), so cost is close to linear in N. The relatives_rm
  per-site IBD requests ratio about 10.
- The first attempt (previous run) at a full-size relatives_rm lineage was killed by the cgroup at 29.4 GB
  after 20 min: that was the kinship recursion, fixed since (section 4).
- Measurements of one lineage per scenario were run in pieces (a process that hit its
  address-space limit keeps its heap, so later requests failed instantly; those were discarded
  and the requests re-run in fresh processes).

## 3. Projection

CPU time, single-threaded (every request now fits; nothing is excluded):

| part | nodes | per node | total CPU hours |
|---|---|---|---|
| rm primary measure | 6 | 2.05 h | 12.3 |
| rm trait-redraw (traits node + measure) | 594 | 85 s | 14.0 |
| rm founder-redraw (population + measure) | 24 | about 105 s | 0.7 |
| rm sweep + the other populations and traits nodes | | | 1.3 |
| am_from_rm primary | 6 | 1.25 h to 3.75 h (take 2.5 h) | 15 (range 7.5 to 22.5) |
| am_from_rm sweeps (population about 40 s + 8 requests) | 36 | about 2 to 3 min | 1.5 |
| relatives_rm | 6 | 1.5 to 2.5 h (take 2 h) | 12 |
| relatives_rm_uk (estimate) | 6 | about 3 h | 18 |
| relatives_am + relatives_am_uk | 12 | 5 to 6 min | 1.1 |
| screening_rm_uk | 20 | 1 min | 0.3 |
| **total** | | | **about 76 CPU hours (range 58 to 100)** |

The wall clock is set by the longest job, about 3 to 4 h (a measure node cannot be split), so with enough cluster share the whole
run ends within about 6 h of the first wave. Peak memory per job: a few GB for everything (1.95 GB measured for relatives_rm,
3.5 GB for am_from_rm before the fix); the allocations in section 5 add a large margin.

## 4. Previously blocking items (state on 2026-12-01)

- **Kinship memory: fixed** (popstatgensim 32975c7). The recursion no longer enumerates ancestor pairs; the six requests that could not
  fit now run at bounded memory (full-size relatives_rm: `mean(Theta_hat; mates)` 24.5 s, d_deg slope 2.5 s, peak 1.95 GB for the node so far).
  Not yet confirmed at full size: the three relatives_rm_uk requests (`mean(Theta_hat; mates)`, the d_deg check at about 40 min, the MRCA
  fraction) and the two am_from_rm requests (mates kinship over 20 generations, 1 to 2.5 h; MRCA fraction). The pilot confirms them.
- **Sheet keys: fixed for expansion**: `SimmgrExecutor.sheet` builds all 780 studies and simmgr expands all 780 (1676 nodes).
- **New simmgr/psgs problem, worked around**: `SimmgrExecutor.write_sheet` writes the sheet with `canonical_json`, which sorts keys.
  In the sorted file the override of `draws` comes before the override of `redraw`; simmgr applies overrides in file order and the
  intermediate completion refuses `draws.founders = 1` ("the study does not say it redraws the founders"), so `simmgr expand-sheet`
  fails on any sheet holding founder-redraw studies. The in-memory sheet expands. `pilot/make_pilot.py` writes the sheet with an
  unsorted `json.dump`; the sheet id is unchanged (it hashes canonically). The fix belongs in `write_sheet` (keep the key order) or in
  simmgr's override application (apply all overrides, then complete once).
- The tool's `measure` features are only `n_requests`, so simmgr cannot learn that a 136-request rm node takes 2 h and a 3-request one 80 s;
  resources are set per class by hand (section 5).

## 5. Pilot and Slurm packing

**Pilot** (`pilot/`, see `pilot/README.md`): replicate 0 of every scenario with all its draws (rm: the primary, 99 trait redraws, 4 founder
redraws), plus replicate 0 of each sweep value: **126 studies in 8 cost classes, 24 array jobs, 46 array tasks**, partition `short`, one core
each, chained with `afterany`. **Expected 12 to 16 CPU hours; cap (allocated time x tasks) 53 CPU hours**; longest limit 8 h; largest memory
16 GB. Its purpose is the resource assessment (simmgr compares predicted and observed time and memory per attempt) and a first judged look;
with one replicate most claims stay inconclusive by design.

| class | studies | per-job allocation (time / memory) |
|---|---|---|
| light (screening, relatives_am, relatives_am_uk) | 3 | 5 to 30 min / 4 GB |
| rm_core (rm primary) | 1 | measure 7 h / 4 GB |
| rm_redraw (99 trait + 4 founder redraws) | 103 | populations 5 min; traits 30 min x 3 tasks; measure 2 h x 3 tasks (35 nodes per task) / 4 GB |
| rm_sweep (Large-Ne, 7 values) | 7 | 5 to 30 min / 4 GB |
| amrm_core | 1 | population 1 h / 8 GB; measure 8 h / 8 GB |
| amrm_sweep (Large-Me 5 values, Moderate-AM 4) | 9 | populations 1 h x 8 / 8 GB; measure 45 min and 2 h / 8 GB |
| relrm | 1 | measure 8 h / 16 GB |
| relrmuk | 1 | measure 8 h / 16 GB |

**Full run**: the same scheme with the full sheets (`SimmgrExecutor.sheet` of the 780 studies, cut into the same classes); the pilot's
resource assessment fixes the per-class numbers first. Expect about 176 population jobs and a few dozen traits and measure tasks, 24 long
measure jobs; fewer than 60 array jobs. Approve the pilot first.

## 6. Claims likely to stay inconclusive at full size

(Counts are from the previous run's toy judgment at the old plan; they were not recomputed for the 36 new am_from_rm sweep studies.)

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

1. Approve the pilot (`pilot/README.md`: one command). It shows whether the unconfirmed items of section 4 fit their allocations and how long the long measure nodes take.
2. Fix the `write_sheet` key-sorting problem (section 4) before the full run, so the tool writes the full sheets itself.
3. Whether to add replicates for the independence-type assumptions (section 6) before the full run, at 2 to 3 CPU hours per extra population of a relatives scenario.
