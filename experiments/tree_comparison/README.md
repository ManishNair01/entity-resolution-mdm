# Isolated decision-tree experiment

Run from the repository root:

```powershell
.venv\Scripts\python.exe experiments/tree_comparison/run.py
```

Settings are owner-approved and local to this experiment. The runner reads the
project database without modifying it, trains all methods on training entities,
and saves models, tree rules and label-free prediction files under `outputs/`.
It writes results into the `experiment.tree_comparison` namespace in the project
metrics ledger and generates `report.md` from that ledger. The output metrics
copy preserves the experimental results independently of ordinary pipeline runs.

The main pipeline does not import or call this runner. The supervised label-use
exception applies only here. Ground-truth columns and IDs are not tree features;
Splink receives opaque IDs and approved standardized fields only.

The validation split is scored for inspection; no settings or cutoffs are selected
from its labels in this fixed experiment. Test labels are used only for reporting.
Tree scores are class-weighted leaf proportions, not calibrated match probabilities.

Read the generated report for limitations before interpreting performance.

## Robustness follow-up

```powershell
.venv\Scripts\python.exe experiments/tree_comparison/robustness.py
```

Uses robustness.yaml to repeat the central-prior comparison across five fixed
entity splits. Reports training/validation/test performance and test groups for
identifier and DOB agreement, disagreement and missingness. Group recall counts
all true pairs in that group, including those excluded by blocking. Predictions
and full metrics are saved separately under robustness_outputs/; the project
ledger namespace is experiment.tree_robustness. The report reads that ledger.
No model parameters or thresholds are selected by this follow-up.

## Frozen-model stress test

```powershell
.venv\Scripts\python.exe experiments/tree_comparison/stress.py
```

Stress settings live in stress.yaml. Fits the approved central-prior models on
training entities once, then perturbs held-out records only. Scores all held-out
pairs in memory and filters to the original or regenerated candidate set. The
fixed mode uses original true candidates as its recall denominator; the regenerated
mode uses all true pairs, so its recall includes blocking losses. Neither the
database nor the models are updated. Change logs omit before/after values and
labels. Outputs are under stress_outputs/; the ledger is experiment.tree_stress.

The synthetic rates and one seed are scenario assumptions, not operational
estimates. Splink parameters stay fixed; term frequencies use each perturbed
scoring population, consistent with the earlier experimental scoring method.

## Error-review evidence

```powershell
.venv\Scripts\python.exe experiments/tree_comparison/error_examples.py
```

Reuses the saved central-prior experiment model, verifies its input fingerprint,
and selects evaluation diagnostics without changing model settings. Produces
waterfalls, parameter charts and error_review.md. Owner explanations are [TBD].
There is no test false positive at the reporting cutoff; the selected false
positive is explicitly from the training population. A blocked test pair is scored
retrospectively only. Ground-truth columns never enter charts or scoring records.
