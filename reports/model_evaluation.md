# Phase 4 — model evaluation

All numbers below come from `reports/metrics.json`, written by the pipeline. Precision, recall and F1 are pairwise and use the same scope as the Phase 3 baseline: every true duplicate pair among all raw records is a possible hit, including pairs that blocking never produced. Undefined means a zero denominator.

## Model

- Records scored: 5,000; candidate pairs scored: 41,057 (exactly the approved Phase 3 blocking union).
- Compared fields: 5; term-frequency adjustment on: surname_std.
- Estimated probability that two random records match: 0.000485097, from the owner's stated assumed recall of 0.4 for the prior's deterministic rule.
- u-probabilities from up to 5,000,000 random pairs, seed 42; EM blocking rules: dob, surname.
- Ceiling on recall from blocking (pair completeness of the union): 0.9959.

## Precision and recall by threshold

A pair is declared a match when its match probability is at or above the threshold. These are reporting points, not the Phase 5 decision thresholds.

### Splink model

| Threshold | Declared matches | True positives | False positives | False negatives | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| p50 | 6,444 | 6,441 | 3 | 97 | 0.9995 | 0.9852 | 0.9923 |
| p90 | 6,343 | 6,340 | 3 | 198 | 0.9995 | 0.9697 | 0.9844 |
| p95 | 6,333 | 6,333 | 0 | 205 | 1.0000 | 0.9686 | 0.9841 |
| p99 | 6,260 | 6,260 | 0 | 278 | 1.0000 | 0.9575 | 0.9783 |

### Phase 3 deterministic baseline

| Variant | Declared matches | True positives | False positives | False negatives | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| dob_postcode | 4,343 | 4,343 | 0 | 2,195 | 1.0000 | 0.6643 | 0.7983 |
| surname_dob | 3,106 | 3,106 | 0 | 3,432 | 1.0000 | 0.4751 | 0.6441 |
| surname_dob_postcode | 2,425 | 2,425 | 0 | 4,113 | 1.0000 | 0.3709 | 0.5411 |

### Comparison

The highest model F1 among the reported thresholds is 0.9923 (`p50`). The highest baseline F1 is 0.7983 (`dob_postcode`). The model's best F1 is higher than the baseline's best.

## Training diagnostics

- Saved model reproduces its stored predictions: same candidate pairs = True; largest difference in match probability = 0.0.
- Comparison levels whose m or u probability was never estimated (scored with a default value instead): none.
- Charts: `reports/model_charts/m_u_parameters.html`, `reports/model_charts/match_weights.html`, `reports/model_charts/match_weights_histogram.html`, `reports/model_charts/parameter_estimates.html`, `reports/model_charts/tf_surname_std.html`.

## Error analysis

[TBD]
