# Pilot: one population replicate of every scenario, through simmgr on Slurm

Purpose: find out, for about 12 to 16 CPU hours, whether the full run's allocations are right, before committing
about 76 CPU hours (`../RUN_PLAN.md`). It runs replicate 0 of each scenario with all its draws (rm: the primary,
99 trait redraws, 4 founder redraws) and replicate 0 of every sweep value: 126 studies, 8 cost classes.
With one replicate most claims stay inconclusive by design; what the pilot answers is memory, time, errors, and
whether the previously blocked requests (relatives_rm_uk, am_from_rm kinship) finish.

Nothing here has been submitted. Frozen inputs: popstatgensim `integration` 32975c7, this directory at c7496cc,
pathMgr dc500eb, simmgr `v2` ce9133d, in `/n/scratch/users/n/nur479/w121001/{psgs,psgw,pathMgr,simmgr}`
(scratch is prunable; if they are gone, re-create them with `git archive` and set `PSGW_CODE`).

## Files

| file | what |
|---|---|
| `classes.json` | the cost classes: which studies, per-kind resource fallbacks (predicted minutes and GB per node; simmgr multiplies by 1.25 and rounds up) |
| `make_pilot.py` | writes `sheets/` and `configs/` from the full requirements (already done; rerun only if `classes.json` changes) |
| `sheets/<class>.json` | the simmgr sheets (written unsorted on purpose, see RUN_PLAN section 4) |
| `configs/<class>.yaml` | one project config per class, all with the same project root `/n/scratch/users/n/nur479/psgw_pilot/project` and the same Slurm setup (modules, `OMP_NUM_THREADS=1`, frozen code on `PYTHONPATH`) |
| `run_pilot.sh` | plan and submit, class by class (`--fake` and `--plan` modes submit nothing) |
| `collect_pilot.sh` | collect, export the records, judge |
| `fake_sbatch.py`, `summarize_calls.py` | the dry run: a recording `sbatch`, and a table with the CPU-hour cap and the ceiling check |

Why classes: simmgr's resource fallbacks are per node kind, and one scenario mixes 2-hour and 1-minute measure nodes (it learns
from `n_requests` only), so each class has its own config and sheet. A class is planned after the previous one is submitted, so a
parent shared with it (the rm base population under the redraw studies) is seen as in flight and the new arrays wait on it
(`--dependency=afterany`) instead of building it twice. Inside a class, `--chain` submits all waves (populations, traits,
measure) together, each array after the arrays holding its parents.

## 1. Look first (optional, submits nothing)

```
cd <this directory>
./run_pilot.sh --fake                       # fake sbatch, project in /n/scratch/users/n/nur479/psgw_pilot_fake
python summarize_calls.py /n/scratch/users/n/nur479/psgw_pilot_fake/fake_sbatch_calls
```

The last command prints the job list and ends with the CPU-hour cap and `CEILING OK` (9 h, 128 GB).

## 2. Submit

```
cd /n/groups/price/nuno/popstatgenwriteups/writeups/statistical_genetics/relative_covariance/verification/pilot   # on the branch holding this directory
./run_pilot.sh
```

It initializes the project, registers the eight sheets, and for each class runs `simmgr plan --chain` then `simmgr submit`.
24 array jobs (46 tasks) go to `short`, one core each. If an `sbatch` call fails, the remaining arrays of that plan are not submitted
(`partially_submitted`); rerun the same class's `plan` and `submit` (`python -m simmgr.cli plan --project-config configs/<class>.yaml
--sheet <id> --chain`).

## 3. Watch

`squeue -u $USER`, and per attempt `python -m simmgr.cli collect --project-config configs/light.yaml` (any class config reads the same registry).
Task logs: `/n/scratch/users/n/nur479/psgw_pilot/project/logs/slurm/`. Expected: everything but the long measure jobs finishes within about
30 min after the populations; the long ones take 2 to 4 h (rm primary about 2 h, relatives_rm about 2 h, relatives_rm_uk about 3 h,
am_from_rm 1.25 to 3.75 h).

## 4. Collect and judge

```
./collect_pilot.sh
```

It runs `collect` for every class, writes `judge/resource_assessment.tsv` (predicted versus observed time and memory per attempt, with a
verdict), exports every record (`judge/results.jsonl`), and runs `check judge` on the pilot's 126 studies (`judge/judged.jsonl`).

## 5. How to judge the pilot

1. **Failures first**: `grep -v ok judge/resource_assessment.tsv`. A verdict `oom` or `timeout` means that class's allocation is too low (raise the
   class in `classes.json`); `ram_tight` or `time_tight` (above 90% of the allocation) means raise it with margin; `over_allocated` (below 25%) means it may
   be lowered for the full run. The numbers to carry into the full run are the observed peak memory (`max_rss_gb`, recorded only for a task alone in
   its array task) and the observed time per class.
2. **Errors in the records**: lines with schema `psgs.measurement_error/1` in `judge/results.jsonl`. After the kinship fix there should be none for the six
   formerly impossible requests (relatives_rm and relatives_rm_uk `mean(Theta_hat; mates)`, the d_deg check, the MRCA fraction, and the am_from_rm
   mates kinship and MRCA fraction). Any `MemoryError` or timeout there is a blocker to report.
3. **Verdicts**: with one replicate, `inconclusive` is expected for statistics that need a spread across populations. A `discrepancy` (a claim failed while
   every assumption it rests on held) is the one outcome that says something is wrong; check each against the toy run before believing it.
4. If all of this is clean, the full run is the same scheme with the 780-study sheets and the corrected per-class numbers.

## Ceiling check

Every job is at most 8 h and 16 GB; total allocated CPU time (tasks x limit, one core) 53.3 CPU hours. Expected use 12 to 16 CPU hours.

## After the run (2026-12-01)

The pilot ran; results and the full run's resources are in `../RUN_PLAN.md` section 7. Files added afterwards:

| file | what |
|---|---|
| `collect_pilot.sh` | now collects with simmgr v2 (`PSGW_SIMMGR`, default scratch `w183301/simmgr`, v2 `4153ae8`), rewrites every plan's resource assessment with it, judges with the frozen psgs and writes the report to `judge/report/` |
| `rerun_founder_redraw.sh`, `configs/rm_redraw_fix.yaml` | the rebuild of the four founder-redraw measures with psgs 32975c7 plus the graft fix e2d55e8 (scratch `w183301/psgs`) |
| `publish_pilot.sh` | the reader bundle and the dashboard panel with current psgs `integration`, into `dash_sidecars/pilot/` |
| `compare_verdicts.py` | pilot verdicts against the toy run's, result by result |
| `full_run_resources.py`, `full_run_resources.{json,md}` | the full run's per-class resources block, CPU hours and wall time from the pilot's trusted figures (founder-redraw studies in their own class `rm_founder`) |
| `archive_pilot.sh` | the durable copy at `/n/groups/price/nuno/psgw_runs/pilot/` (no population or traits artifacts) |
