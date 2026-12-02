# Full run: every scenario at full size, through simmgr on Slurm

The full-size verification run of `relative_covariance.tex` (thesisMgr task-20261202-010134), after the pilot
(`../pilot/`, RUN_PLAN section 7) and the decisions D-0050 to D-0057. Same scheme as the pilot (cost classes, one
config and sheet each, one project root, chained waves), with every replicate.

## Frozen inputs

`/n/scratch/users/n/nur479/wfull/` (`README.txt`), made with `git archive`, never edited, never a live checkout:
psgs `integration` a1aec6a, simmgr `v2` 4153ae8, psgw `verification` dc5bbc6 (tex commit 862c66f), pathMgr
`integration` dc500eb, falconer 3cf6198 (explicit commit, not the `psg-integration` head). The venv resolves
popstatgensim and falconer to the live checkouts, so every job puts the frozen trees first on `PYTHONPATH`.

Run directory `/n/scratch/users/n/nur479/psgw_full/run/` (plan, requirements, resources, sheets, configs, job logs);
project root `/n/scratch/users/n/nur479/psgw_full/project/`; dashboard sidecars `/n/scratch/users/n/nur479/dash_sidecars/full/`
(card, labels, panel, `dashboard_entry.yaml`); durable copy `/n/groups/price/nuno/psgw_runs/full/`.

## Files

| file | what |
|---|---|
| `classes.json` | the 9 cost classes (the pilot's 8 with the founder-redraw studies in `rm_founder`) and their group sizes |
| `resources.py` | per-class resources from the pilot's trusted figures and the am_from_rm profile of task-20261202-010133 (rule in its docstring) |
| `make_full.py` | the sheets and per-class configs from the full requirements and `resources.json` |
| `run_full.sh` | `--fake` (dry run against a fake sbatch), `--register` (init the root, register the sheets), `--submit` (plan and submit each class) |
| `plan_job.sh` | sbatch: compile, plan, labels, resources, sheets/configs, dry run, registration, not-run panel |
| `collect_full.sh` | collect every class, rewrite the resource assessments, node status counts (`--export`: the records) |
| `judge_job.sh` | sbatch: collect, export, judge (frozen psgs), pathMgr's symbolic check, report with reader.json, panel, comparison with the pilot |
| `archive_full.sh` | the durable copy (no population or traits artifacts) |

## Steps

```
sbatch -o $RUN/plan_job.%j.log plan_job.sh $PWD     # plan (dry run) and register; submits nothing for the run
./run_full.sh --submit                              # plan and submit, class by class (after the go)
./collect_full.sh                                   # while it runs
sbatch -o $RUN/judge_job.%j.log judge_job.sh $PWD   # when every node is done
./archive_full.sh
```

Retries follow simmgr's rules: automatic for `not_started_due_to_group_failure` and `failed_node` (at most 2 runs per
node); a timeout or OOM is replanned with `plan --retry-policy timeout|oom` (previous allocation x2, capped at the
class's `max_job_time_minutes`, 9 h, and 128 GB).

`generated/` holds what `plan_job.sh` wrote for this run (configs, `resources.{json,md}`, `classes.tsv`, the dry run's
job list `fake_calls.tsv`); the sheets (3.3 MB) are in the run directory and the durable copy, not in git.

## Outcome (2026-12-02)

- **Run**: 339 array tasks in 27 arrays, all COMPLETED; 1676 nodes (176 population, 720 traits, 780 measure), every one
  succeeded on its first attempt (no retries). 51.3 CPU h used (expected 70 to 85.5; cap 268.8). Closest to a limit: one
  am_from_rm primary measure at 132.5 of 180 min (the other five 85 to 92 min); peak memory 3.1 GB of 8 GB.
- **Judgment** (`../report/`, with the judge fix below): 485 results (472 psgs, 13 pathMgr symbolic): 240 holds, 24 by construction, 44 violated,
  159 inconclusive, 0 error, 13 not run, 5 not applicable; no discrepancies and no unexpected violations. Claims: 60
  confirmed, 11 partly, 51 inconclusive, 7 not run (pilot: 43, 8, 61, 7 discrepancies, 3 errors). The 44 violations are
  by design (assortative-mating scenarios against random-mating boxes, rm_linked against Independent-assortment, and
  Primary-AM on rm). The 2 errors are Founder-equilibrium's `D_matrix(sites=sample(150))` check, whose site sample differs
  by replicate. The first judgment (psgs a1aec6a) gave 2 errors there (238 holds); psgs 417ef50 (judge fix 42a5f1c: a
  mean-aggregated check is judged on per-replicate means when the replicates share no labels) turns them into holds
  (240 holds, 0 errors), nothing else changes. The judge and report code is frozen as `wfull/psgs_judge`; the first judgment
  is kept as `judge/judged_v1.jsonl(.gz)`.
