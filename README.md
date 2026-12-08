# honest-ts-bench

Run record and analysis scripts for the paper

> D. Su, "How Wrong Is a Copied Baseline? A Single-Protocol Audit of Multivariate Forecasting," submitted to ICASSP 2027.

Twelve forecasting architectures were rerun on six datasets (PEMS03/04/07/08, ECL, Traffic) under one fixed
Time-Series-Library configuration with three seeds per cell: 205 model-dataset-horizon cells, 615 runs. Every
number, table and figure in the paper is computed from the record in this repository by the scripts below.

## Contents

| Path | What it is |
|---|---|
| `code/P07-bench-audit/audit.json` | The frozen run record: per-seed test MSE for every run, with machine, harvest date and source file. Records with a `config` or `ablation` tag are not part of the 205 cells. |
| `code/P07-bench-audit/published_corrections.json` | Five transcription errors in the record's published reference values, found by checking all 32 matched cells against the source tables. The record is left unchanged; every script applies these corrections. |
| `papers/P07-bench-audit/audit_numbers.py` | Recomputes every number in the text from the definitions in Eq. (1). Output: `audit_numbers.json`. |
| `papers/P07-bench-audit/make_tables_extra.py` | The coverage, discrepancy-by-horizon, decidability and ECL/Traffic leaderboard tables (`tab_*.tex`) and `numbers_extra.txt`. |
| `papers/P07-bench-audit/make_fig_spread.py` | Fig. 2 (`fig_spread.pdf`). |
| `papers/P07-bench-audit/extra_checks.py` | Further checks quoted in the text. Output: `extra_checks.json`. |
| `papers/P07-bench-audit/sensitivity_canonical.py` | The 205-to-286-cell robustness check. Output: `sensitivity_canonical.txt`. |
| `papers/P07-bench-audit/verify_published.py` | Checks each published reference value against the source papers' tables. It needs local text copies of those papers (not included); its output is `verify_published.json`. |
| `papers/P07-bench-audit/rebuttal_checks.py` | Sensitivity of the decision rule, added during review: threshold scale, leave-one-seed-out, flagged and diverged cells removed, common-coverage subsets, rule versus Welch's test. Output: `rebuttal_checks.json`, `rebuttal_checks.txt`. |

## Reproduce

Python 3 with NumPy and Matplotlib (SciPy for `rebuttal_checks.py`):

```bash
cd papers/P07-bench-audit
python3 audit_numbers.py
python3 make_tables_extra.py
python3 make_fig_spread.py
python3 extra_checks.py
python3 sensitivity_canonical.py
python3 rebuttal_checks.py ../../code/P07-bench-audit/audit.json > rebuttal_checks.txt
```

The outputs committed here were produced by these commands.

## Protocol

Look-back 96, model width 256, three encoder layers, feed-forward 512, eight heads, batch 16, learning rate
5e-4, at most ten epochs with patience three, seeds 0-2. Normalisation statistics are fitted on the training
split only; evaluation uses `drop_last=False`. The record stores the pipeline, look-back and number of seeds;
the other settings are the launch configuration's.

## License

MIT (see `LICENSE`).
