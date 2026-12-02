| class | kind | nodes | per task | pilot node time (min) | pilot peak (GB, source) | allocation | margin (time, mem) | block (time_minutes, ram_gb) | expected CPU h |
|---|---|---|---|---|---|---|---|---|---|
| light | population | 32 | 1 | 0.17 | 0.5 (run_plan) | 15 min, 4 GB | 89.43x, 8.0x | 12.0, 3.2 | 0.1 |
| light | traits | 20 | 6 | 0.04 | 0.2 (run_plan) | 15 min, 4 GB | 58.55x, 20.0x | 2.0, 3.2 | 0.0 |
| light | measure | 32 | 6 | 1.25 | 1.0 (run_plan) | 30 min, 4 GB | 3.99x, 4.0x | 2.1, 3.2 | 0.7 |
| rm_core | population | 6 | 1 | 0.11 | 0.7 (run_plan) | 15 min, 4 GB | 140.9x, 5.71x | 12.0, 3.2 | 0.0 |
| rm_core | traits | 6 | 1 | 0.07 | 0.9 (run_plan) | 15 min, 4 GB | 218.3x, 4.44x | 12.0, 3.2 | 0.0 |
| rm_core | measure | 6 | 1 | 98.19 | 1.427 (slurm) | 240 min, 4 GB | 2.44x, 2.8x | 157.2, 3.2 | 9.8 |
| rm_redraw | traits | 594 | 35 | 0.09 | 0.9 (run_plan) | 15 min, 4 GB | 4.93x, 4.44x | 0.4, 3.2 | 0.9 |
| rm_redraw | measure | 594 | 35 | 0.80 | 0.9 (run_plan) | 60 min, 4 GB | 2.15x, 4.44x | 1.3, 3.2 | 7.9 |
| rm_founder | population | 24 | 1 | 0.14 | 1.2 (run_plan) | 15 min, 4 GB | 108.59x, 3.33x | 12.0, 3.2 | 0.1 |
| rm_founder | traits | 24 | 1 | 0.07 | 0.9 (run_plan) | 15 min, 4 GB | 216.4x, 4.44x | 12.0, 3.2 | 0.0 |
| rm_founder | measure | 24 | 1 | 66.49 | 1.043 (worker) | 180 min, 4 GB | 2.71x, 3.84x | 106.4, 3.2 | 26.6 |
| rm_sweep | population | 64 | 1 | 0.04 | 0.7 (run_plan) | 15 min, 4 GB | 416.02x, 5.71x | 12.0, 3.2 | 0.0 |
| rm_sweep | traits | 64 | 6 | 0.02 | 0.9 (run_plan) | 15 min, 4 GB | 137.93x, 4.44x | 2.0, 3.2 | 0.0 |
| rm_sweep | measure | 70 | 6 | 2.04 | 1.245 (slurm) | 30 min, 4 GB | 2.45x, 3.21x | 3.3, 3.2 | 2.4 |
| amrm_core | population | 6 | 1 | 0.53 | 2.3 (run_plan) | 15 min, 8 GB | 28.14x, 3.48x | 12.0, 3.68 | 0.1 |
| amrm_core | measure | 6 | 1 | 305.68 | 3.218 (slurm) | 540 min (ceiling), 8 GB | 1.77x, 2.49x | 432.0, 5.15 | 30.6 |
| amrm_sweep | population | 32 | 1 | 0.38 | 2.3 (run_plan) | 15 min, 8 GB | 39.38x, 3.48x | 12.0, 3.68 | 0.2 |
| amrm_sweep | measure | 36 | 6 | 0.23 | 2.3 (run_plan) | 15 min, 8 GB | 11.07x, 3.48x | 2.0, 3.68 | 0.1 |
| relrm | population | 6 | 1 | 0.13 | 0.8 (run_plan) | 15 min, 4 GB | 118.49x, 5.0x | 12.0, 3.2 | 0.0 |
| relrm | traits | 6 | 1 | 0.09 | 0.9 (run_plan) | 15 min, 4 GB | 169.33x, 4.44x | 12.0, 3.2 | 0.0 |
| relrm | measure | 6 | 1 | 82.61 | 1.984 (slurm) | 180 min, 4 GB | 2.18x, 2.02x | 132.2, 3.2 | 8.3 |
| relrmuk | population | 6 | 1 | 0.13 | 0.8 (run_plan) | 15 min, 4 GB | 117.93x, 5.0x | 12.0, 3.2 | 0.0 |
| relrmuk | traits | 6 | 1 | 0.09 | 0.9 (run_plan) | 15 min, 4 GB | 168.78x, 4.44x | 12.0, 3.2 | 0.0 |
| relrmuk | measure | 6 | 1 | 207.93 | 2.279 (slurm) | 420 min, 8 GB | 2.02x, 3.51x | 332.7, 3.65 | 20.8 |

Expected 108.5 CPU h; cap (allocated x tasks) 300.0 CPU h; longest chain 306 min.
