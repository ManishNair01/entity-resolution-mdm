# Isolated UCI / Febrl comparison

Run from the repository root:

```powershell
.venv\Scripts\python.exe experiments/uci_transfer/run.py
```

Download the ZIP from [UCI](https://archive.ics.uci.edu/dataset/210/record+linkage+comparison+patterns)
into `data/donation.zip` inside this directory first. The runner reads nested
archives directly. Data downloads are ignored by Git. No new dependency is needed.

The source is Record Linkage Comparison Patterns by Schmidtmann, Hammer,
Sariyar and Gerhold-Ay (2009), DOI 10.24432/C51K6B, licensed CC BY 4.0.

This is a source-data augmentation experiment, not incremental tree fine-tuning.
UCI-only, Febrl-only and mixed trees share exactly the same six features. The
existing depth, leaf size, seed and entity split are reused. No labels or IDs are
predictor features. Source-weight selection uses validation only, with lower
source weight preferred on tied F1. The cutoff is fixed before test evaluation.

Experimental settings include all UCI matches and a Bernoulli 2% sample of
non-matches, balanced class mass per domain, and source/target weight ratios
0.01, 0.1, 1 and 10. They are recorded in settings.yaml and the decision log.
The random sample keeps the source computationally manageable; balanced
class weights change score calibration and are disclosed in the report.

Source records are independent of Febrl. No UCI source-validation claim is made.
The already inspected Febrl split is exploratory. The main pipeline and its
model config are unchanged. Report numbers come from reports/metrics.json under
experiment.uci_transfer; outputs/metrics.json preserves a separate copy.
