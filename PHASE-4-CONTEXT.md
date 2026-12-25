# Phase 4 context — where things stand

Written 2026-10-23 for picking the work back up. `AGENTS.md` is still authoritative and
`OPEN-DECISIONS.md` is the ledger (item 26 lists what the owner owes before Phase 4
closes). This file only summarises; it holds no pipeline metrics. Take any number from
`reports/metrics.json`.

Current phase: 4 (`AGENTS.md`). The owner advances it, not the agent.

## Decided this session (all recorded in the Decided table of OPEN-DECISIONS.md)

| Decision | Owner's choice | Reason on record |
|---|---|---|
| DOB comparison | Keep `date_of_birth_std` as exact match and else; no near-miss level | Owner's reason recorded |
| `postcode_std`, `soc_sec_id_std` | Add a Damerau-Levenshtein (<= 1 edit) level between exact and else | `[TBD — owner to state]` |
| `u_estimation.max_pairs` | Raise from 1,000,000 to 5,000,000 (seed stays 42) and document the contamination | `[TBD — owner to state]` |

`config/model.yaml` holds the second and third. The pipeline and `pytest` were re-run
after the last change: all tests and both guard tests passed, no untrained levels, and
the saved model reproduces its stored predictions exactly.

## Not yet recorded

- **Why only five fields are compared.** Owner's reasoning, not yet written to the ledger:
  address-type fields cannot identify a person on their own (family members share a
  house, and people move), and suburb and state are too common to help. Agent-added
  argument for the owner to adopt or drop: postcode, suburb and state are strongly
  correlated, so including all three would count the same evidence repeatedly
  (Fellegi-Sunter assumes conditional independence). Ask the owner to confirm the
  wording before it is recorded.

## Remaining work, in a suggested order

1. **State the reasons** for the Damerau-Levenshtein and sample-size decisions, in the
   owner's own words, so the `[TBD]` cells can be filled.
2. **Prior recall of 0.4.** State a belief for it that does not come from labels (hard
   rule 1), including why the sensitivity runs at 0.2 and 0.6 (OPEN-DECISIONS item 19)
   matter. The deterministic rule is surname + DOB + postcode.
3. **Write the u-contamination limitation** in README/RULEBOOK (owner-written prose).
   Content: random-sample u estimation assumes sampled pairs are non-matches; this
   dataset is dense in duplicates, so the sample includes true matches; u for DOB exact
   and `soc_sec_id` exact is inflated; a larger sample cuts noise but not this bias. Any
   figure quoted must come from the pipeline, so a metric would have to be added first
   (a new request; ad hoc queries cannot be cited). A separate decision remains open on
   estimating u without the bias (for example EM-estimated u); the Splink 4.0.17 options
   are unverified.
4. **Choose how the error pairs are selected**, then explain one false positive and one
   false negative from the main model:
   - A: the agent writes a stub in `evaluate.py` and the owner implements it
   - B: the agent implements the selector
   - C: the owner writes it in an experiments-style script
   Then write `reports/model_error_analysis.md` by hand (the report embeds it verbatim
   and shows `[TBD]` until it exists). `model.waterfall(db_path, [(id_l, id_r)], out_path)`
   draws the charts. If a threshold has no false positive, say so; do not manufacture one.
5. **Fill the experimental error review** (item 24): the `[TBD]` explanation sections in
   `experiments/tree_comparison/error_review.md`.
6. **Decide where `experiments/` and its four test files go.** They are untracked and not
   part of the pipeline, but `pytest` collects the tests.
7. **Review `src/model.py` line by line** and **explain m, u, match weight and
   term-frequency adjustment without notes**. This is the Phase 4 acceptance gate.
8. **Inspect the training diagnostics** (charts in `reports/model_charts/`, and
   `model.untrained_levels`). Investigate any failure to beat baseline F1 before moving on.
9. **Advance `AGENTS.md` to Phase 5**, only after the items above.

## Facts worth keeping in mind

- **Model fields** (all from `matching_customers`): given name, surname (term-frequency
  adjusted), DOB, `soc_sec_id`, postcode. Address, suburb and state are out;
  `street_number` has no standardised column.
- **Scored pairs** are exactly Phase 3's blocking union; the stage refuses to write
  otherwise.
- **Evaluation scope.** The model is trained without labels on all records and scored on
  the same records, so label-derived metrics are in-sample, not held-out. Do not use them
  to choose comparison levels, thresholds or priors (AGENTS.md "Helping the owner decide").
- **Near-miss and contamination findings** came from label-free ad hoc queries during the
  session, not from the pipeline. In outline: near-miss DOBs were rare among records
  sharing a `soc_sec_id`; near-miss postcodes (including adjacent digit swaps) were
  common, and `soc_sec_id` near-misses fairly common, among records sharing an anchor;
  and u for DOB exact and `soc_sec_id` exact appears inflated by true matches in the
  random sample. They are indicative only (the anchors are imperfect proxies).
- **Interpreter.** Use `.venv\Scripts\python.exe`; the machine default is Python 3.9.
- **Likely interview questions** to rehearse: what a comparison level is; why DOB is
  exact-only but postcode and `soc_sec_id` have a near-miss level; why term-frequency
  adjustment is on for surname; why the prior needs an assumed recall; what bias random
  sampling gives u here; why EM runs twice.
