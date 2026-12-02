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
