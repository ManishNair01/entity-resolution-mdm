# Open decisions

Things the agent needs from the owner, and the decisions already made. The agent
adds to this file whenever it hits a choice that belongs to the owner
(`AGENTS.md`, "Owner-owned decisions"), or makes an assumption to keep moving.

**Owner:** Manish Manoj Nair · **Last updated:** 2026-10-23 (DOB comparison levels confirmed; Phase 4 owner items still open, item 26)

- **Open** — waiting on you. The agent has assumed something in the meantime;
  each entry says what.
- **Decided** — settled. Kept so the reasoning survives, because interview
  questions come from this list.

---

## Open

### 26. What the owner still has to state or write before Phase 4 closes — 2026-10-14

The adopted settings produced the first main-model results (`reports/model_evaluation.md`).
The agent changed no setting after seeing them. These are the owner's, and none of them
can be filled in by the agent:

1. **Error analysis, owner-written, in `reports/model_error_analysis.md`.** The report
   embeds that file verbatim and shows `[TBD]` until it exists. The roadmap needs one
   false positive and one false negative from the *main* model; item 24's packet covers
   the experimental model. Picking the pairs needs ground truth, so it belongs in
   `evaluate.py` or an experiments-style script. The owner did not answer item 18's
   question 7, so nothing was added. If the owner asks, the agent can write a stub or an
   implementation; `model.waterfall(db_path, [(id_l, id_r)], out_path)` already draws the
   charts for named pairs. If a threshold shows no false positive, say so; do not
   manufacture one.
2. **State the reasoning for the assumed recall of 0.4 as a prior belief.** It is close
   to the recall the Phase 3 baseline later measured for the same three-field rule, so
   it needs a stated basis that does not come from labels (hard rule 1). The sensitivity
   runs at 0.2 and 0.6 in item 19 belong in that answer.
3. **State why only five fields are compared** (address, suburb and state are out) and
   whether 1,000,000 sampled pairs is enough. Item 19 records that Splink warned the
   budget may be too small, and no increase was approved.
4. **Review `src/model.py` line by line** (roadmap section 10.1) and **explain m, u,
   match weight and term-frequency adjustment without notes** (Phase 4 acceptance).
5. **Decide where `experiments/` and its four test files go.** They are untracked and
   not part of the pipeline, but `pytest` collects the tests.
6. **Advance `AGENTS.md` to Phase 5** only after the above, as only the owner does.

Read the evaluation scope before quoting a number. The model is trained without labels
on all 5,000 records and scored on the same records; that is not a held-out estimate.
The levels and cutoffs were chosen in an experiment that scored labelled held-out
splits (item 19). Febrl is synthetic.

### 24. Owner explanations for experimental error examples

The owner authorised continuing with the proposed error analysis. The agent
prepared evidence and waterfall charts under experiments/tree_comparison/error_outputs
and a review packet in error_review.md. Owner explanation sections remain [TBD].
The fixed seed-42 model has no test false positives at cutoff 0.5, so the packet
uses an explicitly in-sample training false positive instead of fabricating one.
The test examples separate a scored false negative with identifier/DOB disagreement
from a true pair excluded by blocking. Retrospective scoring of the blocked pair
does not mean normal candidate prediction saw it. Model settings are unchanged.
Main Phase 4 closure and its owner-written interpretation remain outstanding.

### 18. Phase 4 modeling decisions before implementation — settings resolved 2026-10-14

**Resolved 2026-10-14:** the owner said "adopt it" to
`experiments/tree_comparison/model.yaml`, and `config/model.yaml` now holds those values
unchanged (see Decided). Slots 1–6 below are answered. Slot 7, where the error-pair
selector lives, was not answered, and what the owner still has to state or write is
item 26. The text below is kept as the record of what was asked.

Phase 4 became current after the owner's Phase 3 closure sign-off on 2026-10-02.
Still needed: fields and comparisons, comparison levels and similarity cutoffs,
term-frequency adjustments, prior-estimation settings, random-sampling settings
and fixed seeds, and EM training blocking rules. These are distinct from the
approved Phase 3 candidate-generation blocks. The working plan lists the
implementation and evaluation steps; no modeling defaults have been assumed.

**Update 2026-10-03.** The agent built the decision-neutral wiring (`src/model.py`,
`tests/test_model.py`) and an empty skeleton, `config/model.yaml`, with one slot per
decision below. `src/model.py` refuses to run while any slot is empty and the pipeline
does not call it yet, so no model has been trained on the real data and no Phase 4
number exists. Splink 4.0.17's API was checked against the installed package first
(the calls are listed in the `src/model.py` docstring). What it needs from you, by
slot:

1. **`comparisons`: which fields, and the levels of each.** `matching_customers`
   offers `given_name_std`, `surname_std`, `address_1_std`, `address_2_std`,
   `suburb_std`, `state_std`, `date_of_birth_std`, `postcode_std` and
   `soc_sec_id_std`. There is no `street_number_std`: that field is not standardized
   in Phase 2, so it cannot be compared without a Phase 2 decision. Each level is one
   of `null_level`, `exact_match`, `jaro_winkler`, `jaro`, `jaccard`, `levenshtein`,
   `damerau_levenshtein`, `absolute_date_difference` or `else_level`, with the cutoff
   where the type takes one. `date_of_birth_std` is text (`%Y-%m-%d`), so a date level
   needs `input_is_string: true` and a `datetime_format`.
2. **Term-frequency adjustment:** which fields, set per field on its `exact_match`
   level. The roadmap requires at least one.
3. **`prior`:** the deterministic rules that estimate the probability two random
   records match, and the **recall you assume those rules have**. Splink scales the
   observed count up by that recall, so it is a belief you state and defend. It must not
   be read off `evaluate.py` or the Phase 3 baseline results, which would use labels to
   set a model parameter (`AGENTS.md` hard rule 1).
4. **`u_estimation`:** `max_pairs` (the full population is 12,497,500 pairs, per
   `blocking.full_pair_count`) and a fixed `seed`.
5. **`em`:** at least two blocking rules, `convergence` and `max_iterations`. Splink does
   not estimate a field's m-probabilities in a session whose blocking rule uses that
   field, so each compared field must be left out of at least one rule; the loader
   refuses a configuration that breaks this.
6. **`thresholds`:** the match probabilities at which Phase 4 reports precision and
   recall (a pair counts as a match at or above the value). These are evaluation
   points, not the Phase 5 thresholds.
7. **Error analysis.** Picking one false positive and one false negative needs ground
   truth, so the selection has to be a function in `evaluate.py`, which the agent does
   not edit unless asked. `model.waterfall(db_path, [(id_l, id_r)], out_path)` draws the
   waterfall chart for pairs you name. Say if you want a stub or an implementation of
   the selector in `evaluate.py`.

*Assumed while building the wiring, overrule any of them (also listed under
"Assumptions recorded in code"):* output locations; Splink's own defaults for
everything the config does not name. (The stage was wired into `run_pipeline.py` on
2026-10-14, with the guard fixture redirect.)


### 11. What does the stricter verification process do for extreme ages?

The owner selected two enhanced-review bands: completed age under 18 and age 100
or older. Records in either band should be available in a separate review table.
Age must be calculated against a fixed reference date so repeated runs do not
change merely because the current date changed.

Owner rationale for the younger band: minors can face distinct consent and
identity-verification requirements and may have fewer standard identity
documents. This means a different, age-appropriate verification path rather than
automatic invalidation or a presumption of greater risk. Australian guidance
makes the exact process context-dependent: the Privacy Act has no single age of
consent and capacity is assessed case by case, while AUSTRAC supports risk-based
alternative identity procedures when standard documents are unavailable. The
precise business domain is therefore still needed.

Evidence for the minor pathway is settled: accept a birth certificate or birth
extract, a current student card, or a recent school-principal letter containing
the minor's name, residential address and attendance information. If those are
unavailable, use a documented referee process appropriate to the customer's
circumstances. Do not collect vaccination records solely for identity
verification because they expose health information beyond what this purpose
requires.

Severity policy is settled: one missing primary identity feature is a warning
because `soc_sec_id` can substitute; two missing or unusable primary features is
an error; an impossible DOB is an error and unavailable for matching; an invalid
state code before an approved correction is a warning; and a missing
`given_name` is not a violation because it is optional.

Text-normalization policy is settled for `given_name`, `surname`, `address_1`,
`address_2` and `suburb`: trim surrounding whitespace, collapse repeated internal
whitespace and lowercase letters. Preserve apostrophes, hyphens, word order and
the words themselves. Do not correct spelling or expand abbreviations without a
separate explicit mapping.

DOB-standardization policy is settled: preserve `date_of_birth`; parse valid
`%Y%m%d` values into an ISO `date_of_birth_std` value formatted `%Y-%m-%d`; set
the standardized value to NULL when the source is missing or fails strict
calendar parsing; record impossible dates as errors; and calculate age only from
the standardized date using a fixed reference date.

Postcode and identifier policy is settled: trim surrounding whitespace; require
exactly four digits for `postcode` and seven digits for `soc_sec_id`; treat a
value that fails its observed format as unavailable for identity matching;
preserve and flag the source value; and do not strip internal punctuation or
letters because doing so could turn corruption into a plausible identifier.

Address abbreviation mappings are settled for whole words: `vlge → village`,
`locn → location`, `mt → mount`, `hse → house`, `flr → floor`, and `unt → unit`.
`st` is expanded contextually: at the beginning of an address component it means
`saint`; elsewhere it means `street`; and the exact adjacent tokens `st reet`
become the single word `street`. Inspection shows this handles every observed
context and avoids maintaining a subjective dictionary of "Christian first
names."

Completeness policy for the remaining customer fields is settled: `given_name`,
`street_number`, `address_1`, `address_2`, `suburb` and `state` are optional.
Their missingness remains visible in profiling but does not itself create a DQ
violation or make a record unusable. A supplied optional value can still violate
a validity rule, and every optional field may contribute supporting match
evidence when present.

Invalid-format `postcode` and `soc_sec_id` values are field-level errors. They do
not automatically make the whole record unusable; the composite identity-evidence
rule separately evaluates whether three usable signals remain after invalid and
missing values are treated as unavailable.

Age is calculated as completed years on the fixed reference date 2026-09-22 for
both review bands. This matches the project's synthetic metadata reference date
and keeps results deterministic across runs.

Age-review routing is settled for Phase 2: a calendar-valid DOB remains identity
evidence; the customer stays in `std_customers` and remains eligible for matching;
and a separate table references the record by `unique_id` with calculated age,
fixed calculation date, reason (`minor_verification` or `age_100_plus`) and an
initial `pending` status. The table references rather than duplicates the
customer record. Whether a pending review blocks automatic merging is deferred
to the Phase 5 threshold decision.

Deferred, none of it needed for Phase 2 (reconciled 2026-10-01: eligibility for
ordinary matching while review is pending is settled above and in Decided, so it
is no longer listed as open): whether a pending review blocks *automatic merging*
(Phase 5, with the thresholds); which evidence the 100+ pathway examines; and
what review outcomes are recorded (before any review workflow is built). An
extreme age alone does not establish death, staleness or identity fraud; those
are possible investigation hypotheses rather than DQ findings.

External research supports the threshold as a review signal. AIHW estimates
6,181 Australians aged 100+ in 2022, or 238 per million residents (0.0238%). The
research is summarized in `reports/Centenarian prevalence and review.md`.
Project-specific age counts and comparison ratios remain `[TBD]` in that report
until the pipeline produces them in `reports/metrics.json` during a run.

### 13. Agent choices made while implementing the Phase 2 rules — resolved 2026-10-01

Owner update (2026-10-01): keep the reference date 2026-09-22; trim padded DOBs
before strict parsing; display NULL as `[Missing]` while retaining database NULLs.
These choices are recorded under Decided. No acceptance of the remaining
assumptions is implied, including future-DOB handling or blank-to-NULL conversion.

**Superseded 2026-10-01, later the same day (owner, in chat):** the owner
accepted every remaining assumption below as written. That includes the two the
earlier note singled out: a DOB after the reference date stays in no band and no
rule flags it, and a string that is blank after trimming stays an empty string
rather than becoming NULL. The assumptions are kept below as the record of what
was accepted; the acceptance is under Decided. Only the Phase 2 assumptions in
this item are covered. The Phase 3 assumptions (items 15 and 17, and the Phase 3
list under "Assumptions recorded in code") are separate and are not accepted by
this.

*Assumed, overrule any of them:*

- `present` is the one completeness check that fails on NULL; a blank
  (whitespace-only) string also fails it. Every other check still passes NULL.
  A string that is blank after trimming stays an empty string rather than becoming
  NULL, so it fails `present` and is *also* a value to the validity rules (a blank
  postcode would raise DQ-C-003 and DQ-V-002). Not observed: a query of
  `raw_customers` on 2026-10-01 found no blank string in any column.
- `DQ-C-004` (`minimum_identity_evidence`) counts a signal as usable only when
  the value is non-NULL **and** passes its `usable_when` check. `soc_sec_id`
  contributes at most `max_substitutes` signals. The value recorded in
  `dq_violations_*` for this rule is the text `usable_signals=<n>`.
- `standardized_format` is used instead of `format` whenever a rule reads a
  `<field>_std` column, so `DQ-V-001` reads the raw DOB as `%Y%m%d` and the
  cleaned one as `%Y-%m-%d`. Because the cleaned DOB is NULL when impossible,
  `DQ-V-001` reports zero in the cleaned pass and `DQ-C-002` rises by the same
  records: the impossible DOBs are reclassified as missing, by design.
- `on_error: null` in `dq_rules.yaml` loads as YAML null, not the string `"null"`;
  `normalize_date` accepts both. The config was not edited.
- Age is completed years from `date_sub('year', dob, reference)`. A DOB after the
  reference date gives a negative age and is in no band, and no rule flags it.
  Not observed in the data; say if you want a rule for it.
- `age_review` is a separate stage after `dq_std`. Its metrics are
  `age_review.reference_date`, `.flagged_count` and `.flagged_by_reason`.
- The header of `config/dq_rules.yaml` lists the check and transform types
  without `present`, `minimum_identity_evidence`, `replace_phrases` or
  `replace_contextual_word`. The config is owner-authored, so it was not edited.

*Added 2026-10-01 while fixing the review findings. These are how the engine reads
policy you already settled; none changes a rule's meaning on this data (a run
before and after the fix gave the same metrics apart from one new config echo,
`age_review.output_table`).*

- **"Whitespace" means any whitespace, not only spaces.** Trim, collapse and the
  `present` / `not_blank` / `in_set` checks all use ASCII whitespace plus Unicode
  separators such as the non-breaking space (`dq_rules.WHITESPACE`). DuckDB's own
  `TRIM` strips spaces only, so a tab-padded value used to survive "trim" and a
  tab-only surname used to count as present.
- **A date is valid only if it is exactly what the format writes.** DuckDB's
  parser reads `1970011` as 1970-01-01 and tolerates padding, which would invent a
  date the source never held. `DQ-V-001`, the DOB signal in `DQ-C-004` and
  `normalize_date` now accept a value only if re-formatting the parsed date
  reproduces it, so a seven-digit DOB is invalid and becomes NULL. Padding is now removed
  first by the owner-approved DOB standardization step.
- **Padded DOBs are now trimmed (owner decision, 2026-10-01).** The DOB chain
  trims surrounding whitespace before strict parsing. Raw checks still flag
  the original padded representation; the standardized date can be valid.
  Short dates, internal whitespace and impossible calendar dates remain invalid.
- **Age-review output is protected.** `output_table` may not be `raw_customers`,
  `std_customers` or any `dq_violations_*` table, and the stage refuses to replace
  an existing table that does not have its own columns (so it cannot overwrite a
  later phase's table either). Before the fix, `output_table: raw_customers`
  silently replaced the raw table.
- **A switched-off or renamed age review cleans up after itself.** With no
  `age_review:` section the stage drops its earlier output table and removes its
  `age_review.*` metrics; renaming the output drops the old table. It only drops a
  table that has exactly the age-review columns, whatever name a metrics file
  claims. New helper: `ingest.remove_metrics`.
- `RULEBOOK.md` was not edited (owner-written). Its §1.2 and §1.4 say "a real
  calendar date in `YYYYMMDD`" and "trim surrounding whitespace"; the engine now
  enforces those literally. Add a sentence if you want strictness spelled out.

### 14. Is the current phase now 3? — resolved 2026-10-01

*Raised by the agent, 2026-10-01.* The owner asked in chat to continue with
Phase 3 after PR #8 merged. `AGENTS.md` still said "Current phase: 2" with the note
"owner updates this", and the working plan says the owner advances it. Items 12
and 13 were both still Open at the time.

**Resolved 2026-10-01:** the owner said yes. `AGENTS.md` now says "Current phase: 3"
(see Decided). Kept here as the record of the question; move it out when you
next tidy the ledger.

### 16. The `evaluate.py` interface (owner-written) — resolved 2026-10-01

*Raised by the agent, 2026-10-01.* Per roadmap §10.1 you write `src/evaluate.py`,
including pairwise precision/recall/F1 and pair completeness, and `AGENTS.md` hard
rule 6 says the agent does not edit it unless asked. The baseline and blocking code
has to hand it something to score, so the contract matters.

*Contract (proposed here, accepted 2026-10-01 together with the stub):* each stage
writes a new table of canonical unordered pairs `(unique_id_l, unique_id_r)` with
`unique_id_l < unique_id_r`, no self-pairs and no duplicates, and `evaluate.py`
joins such a table to ground truth on `unique_id`. Pair tables never carry
`rec_id` or `true_cluster_id`.

**Resolved 2026-10-01:** the owner chose the stub. The agent created
`src/evaluate.py` with two signatures only, `pairwise_metrics(db_path, pairs_table)`
and `pair_completeness(db_path, pairs_table)`, each with a docstring and
`raise NotImplementedError`; the owner writes the bodies. Each variant or rule gets
its own table (`baseline_pairs_<id>`, `blocking_pairs_<id>`,
`blocking_pairs_union`), so one function can score any of them.

*Assumed:* `evaluate.py` is not wired into `run_pipeline.py` while it is a stub, so
no precision, recall, F1 or pair-completeness number exists yet.

**Update 2026-10-02:** the owner explicitly requested implementation of both
functions, superseding the stub-only instruction for this task. Both bodies now
exist. The owner also delegated undefined-value behaviour: a zero denominator
returns `None` (JSON null); F1 is calculated directly as `2TP/(2TP+FP+FN)`.
Malformed pairs and incomplete ground truth raise `ValueError`. The functions
read the database without modifying it. The referenced worked-examples note
could not be found, and the owner indicated it likely does not exist; independent
hand-calculated examples are in `tests/test_evaluate.py`. Pipeline wiring was subsequently authorized on 2026-10-02 and is now complete.
The evaluation stage runs after blocking and writes baseline pairwise metrics,
per-rule pair completeness and union pair completeness to reports/metrics.json.
The pipeline completed successfully; no matching or blocking policy changed.


---

## Needed before the next phase

Review update (2026-09-29): targeted review reproduced five gaps in raw-table
preservation, age-review output name protection, strict DOB format validation,
surrounding-whitespace handling, and stale outputs when age review is disabled.
**Fixed 2026-10-01**, each reproduced first and now covered by a regression test
that fails against the old code (the tests are in `tests/test_dq_rules.py`,
`tests/test_standardize.py` and `tests/test_phase2_rules_config.py`; the two guard
tests were not touched). The behaviour is described under item 13, "Added
2026-10-01". These were implementation findings against existing contracts; no
owner policy was selected or changed.

Planning update (2026-09-29): `WORKING-PLAN.md` sequences all phases and their
owner/agent handoffs. Planning does not advance the current phase or settle any
open policy. Reconciliation done 2026-10-01: item 8's historical text now matches
the populated config and Phase 2, and the stale item 9 reference is gone (the
state-correction decision is under Decided). Item 11's auto-merge question
belongs to Phase 5; broader review-workflow details must be settled before their
implementation. Future phase decisions are listed in the working plan and should
receive individual Open entries when those phases require owner input. No new
default is assumed.

**Phase 2 — DQ rules.** The engine, check types, transforms, age-review stage and
their tests are in place (`src/dq_rules.py`, `src/standardize.py`,
`src/age_review.py`). Items 12 and 13 are resolved, and the owner confirmed
`RULEBOOK.md` section 1 on 2026-10-02 (see Decided). **No owner item for Phase 2
remains open in this ledger.**

**Phase 3 — baseline and blocking.** The pair engine, the baseline and blocking
stages, both config files (with the owner's adopted roadmap examples) and their
tests are in place; the stages run in `run_pipeline.py`. `src/evaluate.py` is now
implemented by explicit owner request and checked independently. Evaluation is
now wired after blocking, and the pipeline publishes its results in
`reports/metrics.json`, following explicit owner authorization on 2026-10-02.
The owner approved all four blocking rules as final on 2026-10-02. RULEBOOK.md
section 2 now documents the approved rules, rationale, current pipeline metrics
and limitations. Items 15 and 17 are resolved. The owner signed off closure on
2026-10-02, including the completed prose. Phase 3 is closed; Phase 4 is current.

**Technical closure review, 2026-10-02:** reviewed the current working-tree diff
and new files against roadmap section 10.4. No closure-blocking defects found.
The complete test suite and both guard tests passed; two fresh full pipeline
runs produced identical metrics and database tables. Evaluation invariants and
all Phase 3 rulebook result rows were checked against current pipeline output.
The final union meets the configured completeness target. No dependency or
later-phase scope change was introduced. Existing guard tests were unchanged.
The configured completeness target is currently checked during acceptance,
not enforced as an automatic pipeline failure; this is a disclosed limitation,
not a new policy decision. Owner sign-off and the phase update are now complete.
The changes were committed in the Phase 3 close-out PR on 2026-10-02.

**Phase 4 — probabilistic matching.** Started 2026-10-03; settings adopted and the
pipeline run on 2026-10-14. The model stage, its evaluation and
`reports/model_evaluation.md` are in `run_pipeline.py`, two full runs gave
byte-identical tables, metrics, model JSON, report and charts, and the full test suite
and both guard tests passed. The measured results are in `reports/metrics.json` and
`reports/model_evaluation.md`; this ledger does not repeat them. Phase 4 is **not
closed**: the acceptance checks that are the owner's (error analysis, explaining m, u,
match weight and term-frequency adjustment, reviewing `src/model.py`) are item 26.

---

## Decided

### 25. Scope of error-review preparation — 2026-10-04

"Continue" authorised evidence preparation after the proposed error-analysis step.
Use the isolated model and label-use exception to select diagnostics, not to tune.
Keep owner-written src/evaluate.py unchanged. Ground truth is used only for
evaluation selection; charts receive scored records without source or cluster
labels. The explanation is owner-owned and is left as a placeholder in the packet.
The evidence runner reuses the saved central-prior model and verifies its input
fingerprint. Numbers are persisted under experiment.error_examples in the project
ledger; packet numbers come from that ledger. Nothing is wired into the main flow.

### 23. Frozen-model perturbation stress test — 2026-10-04

The owner said "continue" after the recommended perturbation of held-out records.
This authorises an isolated synthetic stress experiment, not main model changes.
Reuse split seed 42, central prior recall 0.4 and all approved model settings.
Train once, keep model parameters and tree structures frozen, edit test records
only, and keep entity identity constant for evaluation.

Experimental scenario assumptions: mild/moderate/severe additional edit rates
5%/15%/30% for name swaps, DOB offsets and identifier digit substitutions, with
2%/5%/10% missingness across comparison fields. Missingness takes precedence;
edit rates apply conditionally to initially nonmissing values not made missing.
DOB offsets are -7, -3, -1, 1, 3, 7 days. Fixed perturbation seed 20261004.
These values are exploratory assumptions in stress.yaml, not owner-selected main
DQ policy or measured real-world error rates. Already missing values remain missing.

Fixed-candidate recall uses all original true candidates as its denominator;
regenerated-candidate recall includes all true pairs, including blocking losses.
Splink parameters remain frozen but scoring-population term frequencies are
recomputed, as in preceding experiments. Score all held-out pairs in memory to
evaluate the original pairs after edits; never read evaluation labels into scoring.
Metrics and change counts go into experiment.tree_stress in the project ledger,
with a separate experimental copy and generated report. No promotion or retraining
on perturbed labels. This is one reused synthetic-data split and perturbation seed.

### 22. Five-split robustness checks — 2026-10-04

The owner said "proceed" to the recommended next task: repeat the original
Splink-versus-trees comparison across five entity-separated splits and break down
performance by identifier and DOB evidence. This continues the isolated label-use
permission; it does not promote any tree or authorise main-flow changes.

Reproducibility choices: split seeds 42–46, the central approved prior recall 0.4,
and all original training settings fixed. Sampling and tree seeds remain 42 so
only entity assignment changes. Report all original cutoffs; summarise at 0.5.
No validation or test tuning. Subgroups include agreement, disagreement and missing
on either side, both marginally and jointly. Full true-pair subgroup denominators
include blocking losses. Repeated splits overlap; pooled counts are appearances,
not independent observations. Metrics are under experiment.tree_robustness in the
project ledger, with a separate experimental copy. No perturbation stress test is
included in this task. Main model config and src/evaluate.py remain unchanged.

### 21. Isolated UCI source-data augmentation — 2026-10-04

The owner approved trying UCI-only, Febrl-only and weighted mixed-data trees after
the proposed common-feature alignment and validation-only source-weight selection.
Labels remain restricted to this experimental training/evaluation scope, not main
Splink training. No changes to src/evaluate.py or the main pipeline were made.

Implementation choices recorded for reproducibility: reuse the previously approved
entity split, seed and tree limits; six common exact-agreement features (primary
given-name/surname component, DOB day/month/year, postcode); missing encoded -1;
retain every UCI match and a deterministic Bernoulli 2% sample of non-matches;
equal class weight mass within each domain; source/target weight ratios 0.01, 0.1,
1 and 10, chosen by validation F1 at fixed cutoff 0.5, preferring lower weight on
ties. These choices are isolated experimental assumptions, not main model policy.
The raw UCI download is Git-ignored and attributed to its creators under CC BY 4.0.
All computed results are under experiment.uci_transfer in reports/metrics.json;
experiments/uci_transfer/report.md reads only that ledger for numbers.

Limitations: Febrl split was previously inspected, so this is exploratory; UCI name
components and Febrl full names are approximately aligned; the six-feature model
cannot be directly compared with the earlier five-feature model, which includes
identifiers and fuzzy-name levels. No UCI held-out performance claim is made.

### 19. Isolated tree experiment settings — approved 2026-10-04

The owner accepted the proposed five-field model, surname TF, DOB and surname EM
blocks, entity-disjoint 60/20/20 split, seed 42, depth 4, minimum leaf size 20,
all blocked training pairs with balanced class weights, and pseudo-label cutoff
0.95. They then approved prior recall 0.40 with sensitivity runs at 0.20 and 0.60.
The isolated settings are in experiments/tree_comparison/{model,settings}.yaml.
Both trees use the same five comparison-level features, not raw values or IDs.
Ground truth is used for entity splitting, supervised training targets and scoring;
Splink receives no labels. No test-label tuning or validation threshold selection
was performed. Main configuration and pipeline are unchanged. Results produced
by the runner are in reports/metrics.json under experiment.tree_comparison;
the report is generated from that ledger. No model is promoted automatically.

Limitations: one synthetic-data split; existing blocking rules had earlier
dataset-wide evaluation; tree class weighting means scores are not calibrated;
Splink held-out term frequencies use the scoring population. Splink warns the
approved random-pair budget may be too small. No unapproved increase was made.

### 20. Scope and label permission for tree experiments — 2026-10-04

The owner said "Try out both" after being offered (1) a tree trained on Splink
predictions with truth used for evaluation and (2) a supervised tree trained on
a separate labelled population. This authorises training labels only for the
isolated supervised experiment and entity separation for experimental evaluation.
Labels and source IDs must never be features or enter Splink training. The main
pipeline, src/model.py, src/evaluate.py and their existing guard rules remain
unchanged. No model is promoted into the main flow by this authorisation.


| Date | Decision | Notes |
|---|---|---|
| 2026-10-23 | Raise `u_estimation.max_pairs` from 1,000,000 to 5,000,000 and document the u-contamination limitation | Owner chose to raise the limit and document the contamination; asked for the number, owner chose 5,000,000 (options: keep 1,000,000; raise; open a separate decision on estimating u without contamination; other values offered were 2,000,000 and all 12,497,500 pairs). Owner's reason: [TBD — owner to state]. Basis the owner saw: the thinnest level (`soc_sec_id` within one edit) had few sampled pairs. A label-free check by the agent (queries over all pairs, not pipeline metrics, so no figures recorded here) also indicated that the random sample includes true matches, so u for DOB exact and `soc_sec_id` exact is inflated, by far more for `soc_sec_id`; the larger sample reduces noise but does not remove this bias. Limitation to be stated by the owner in README/RULEBOOK (owner-written prose). Estimating u without the bias (for example EM-estimated u) was not chosen and remains an option. Seed stays 42. |
| 2026-10-23 | Add a Damerau-Levenshtein (<= 1 edit) level to `postcode_std` and `soc_sec_id_std`, between exact match and else | Owner chose option 2 for both. Options considered: (1) exact and else, unchanged; (2) add a Damerau-Levenshtein <= 1 level; (3) add a plain Levenshtein <= 1 level (misses adjacent digit swaps). Owner's reason: [TBD — owner to state]. Evidence the owner saw: Phase 1 notes record swapped-digit postcodes (label-derived, so not usable to choose levels), and agent-run label-free queries (not pipeline metrics, so no figures recorded here) found one-edit and adjacent-swap differences common for postcode among records sharing a `soc_sec_id`, and fairly common for `soc_sec_id` among records sharing surname and DOB. Anchors are imperfect proxies. Changes `config/model.yaml` from the 2026-10-14 adopted values; the model must be re-run and all Phase 4 results from before this change are superseded. Blocking is unchanged (exact keys). |
| 2026-10-23 | Keep `date_of_birth_std` as exact match and else only (no near-miss DOB level) | Owner chose option 1. Options considered: (1) exact and else, unchanged; (2) add a Levenshtein-1 level; (3) add an `absolute_date_difference` level. Owner's reason: a near-miss DOB level does not clearly help unless it is checked against the truth labels, which the ruleset does not allow for choosing model settings. Phase 1 profiling showed no DOB corruption other than impossible dates (owner's reading). An agent-run, label-free query (not a pipeline metric, so no figures recorded here) found near-miss DOBs rare among records sharing a `soc_sec_id`. No config change: `config/model.yaml` already holds this choice. |
| 2026-10-14 | Adopt `experiments/tree_comparison/model.yaml` as the main `config/model.yaml` | Owner said "adopt it". Copied with no value changed: five compared fields, surname term-frequency adjustment, deterministic prior rule surname + DOB + postcode with assumed recall 0.4, 1,000,000 sampled pairs with seed 42, EM blocking rules on DOB and on surname, and reporting thresholds 0.5, 0.9, 0.95 and 0.99. Closes the settings of item 18. Their rationale is owner prose and is item 26. |
| 2026-10-02 | Sign off Phase 3 closure and advance to Phase 4 | Owner explicitly signed off the closure review and requested the necessary file updates. Phase 3 roadmap and working-plan checklists are complete; AGENTS.md now sets Phase 4. Final rules, input policy, evaluation conventions and RULEBOOK.md section 2 are accepted. This does not select Phase 4 modeling settings. |
| 2026-10-02 | Resolve item 17: retain all four blocking rules as final | Owner answered yes to retaining surname, date_of_birth, postcode_given_initial and soc_sec_id, and authorized the Phase 3 rulebook section. The existing deduplicated union already uses exactly this set; no subset mechanism is needed. The 99% target remains in config/blocking.yaml. RULEBOOK.md section 2 records the measured results from the current pipeline run. |
| 2026-10-02 | Approve the proposed Phase 3 baseline variants and blocking experiment | Owner said "continue" after the proposals: retain surname + DOB + postcode; add surname + DOB and DOB + postcode; test exact valid soc_sec_id alongside the three existing blocking candidates. Final blocking selection follows measurement. |
| 2026-10-02 | Set blocking pair-completeness target to 99% | An acceptance target, not an assumed result; stored as 0.99 in config/blocking.yaml. |
| 2026-10-02 | Resolve item 15 with separate matching input | matching_customers retains every opaque ID and configured standardized field, masks fields flagged invalid by dq_std as NULL, and preserves earlier tables. Baseline and blocking in the pipeline read it. No ground-truth columns are carried. Missing and empty values never count as agreement. |
| 2026-10-02 | Accept item 17 conventions | Reduction ratio is 1 minus candidate pairs divided by n(n-1)/2; retain the existing YAML variants/match_on and rules/keys structures. |
| 2026-10-02 | `RULEBOOK.md` section 1 confirmed as written | Owner sign-off on §1.1–§1.5 (blob `826a1b6`, last changed in `8afec69`). The agent cross-checked it against `config/dq_rules.yaml` the same day: all 8 rule ids and fields, the stated severities, the `DQ-C-004` parameters, the validity formats, all 9 standardization chains, all 27 state corrections and all 9 address expansions, and the age-review parameters match. Five points were noted and left unedited by the owner's choice, so they stand as written: (1) "invalid postcode and `soc_sec_id` become unavailable as identity evidence" holds for the `DQ-C-004` count, while keeping them out of the matching input is open item 15; (2) the severities of `DQ-C-004` (error), `DQ-V-001` (error) and `DQ-V-004` (warning) are not stated in the rulebook; (3) the rulebook does not state what happens to a record that fails `DQ-C-004` (decided separately: it stays in matching and is never auto-merged); (4) a DOB after the reference date is in no age band, which §1.3 does not mention; (5) the rule descriptions in the config and the rulebook are worded differently, though the config header calls them the same sentence. The Phase 3 baseline and blocking prose is not yet written. |
| 2026-10-01 | Accept all remaining item 13 assumptions as written | Closes item 13. Accepted as written: `present` fails on NULL and blank; a string blank after trimming stays an empty string (not NULL); `DQ-C-004` counts a signal only when non-NULL and valid, with `soc_sec_id` capped at `max_substitutes`; impossible DOBs are reclassified as missing in the cleaned pass; `on_error: null` loads as YAML null; a DOB after the reference date is in no band and flagged by no rule; `age_review` is a separate stage after `dq_std`; the `dq_rules.yaml` header is not updated for the newer check types. Also accepted, from the 2026-10-01 review fixes: whitespace means any whitespace, dates must exactly match the format, the age-review output name is protected, and a switched-off or renamed age review cleans up its table and metrics. Phase 3 assumptions are not covered. |
| 2026-10-01 | Item 12 resolved: retain age bands as a policy demonstration | Document the synthetic-data limitation in README; minor routing is covered by unit tests. Keep the reference date 2026-09-22. No threshold change. |
| 2026-10-01 | Trim padded DOBs before strict parsing (item 13) | Add trim before normalize_date; preserve raw DOBs. Raw format violations remain visible, while valid trimmed dates become usable in standardized data. Internal corruption remains invalid. |
| 2026-10-01 | Display NULL values as `[Missing]` (item 13) | Display-only placeholder; keep database NULLs and JSON nulls. Empty-string policy is unchanged. Applied to the existing profile value renderer and unavailable length values; future review screens must use the same display convention. |
| 2026-09-22 | Python 3.11 via `py -3.11`; venv at `.venv` | The machine's default `python` is 3.9 |
| 2026-09-22 | Repo `entity-resolution-mdm`, public, MIT | Description and topics set in the GitHub UI |
| 2026-09-22 | Derive synthetic values by hash, not RNG | Makes the fresh-clone test reproducible across platforms, Python versions and input order |
| 2026-09-22 | `unique_id` = rank of a hash of `rec_id` | Sequential IDs in `rec_id` order would have leaked the entity through the key itself |
| 2026-09-22 | Commit the reports, ignore `reports/metrics.json` only | `profile.md` and the scorecard are deliverables; the metrics file churns every run |
| 2026-09-22 | Synthetic `source_system` and `last_updated` | Roadmap §2. Uniform over CRM / ERP / WEB_FORM and over the 3 years to 2026-09-22; documented as synthetic in the README |
| 2026-09-23 | No second issue tracker: reverted the GitHub-issues / triage-label / ADR skill setup | `AGENTS.md` and `OPEN-DECISIONS.md` already carry the decisions for a solo, single-repo project; the setup duplicated that ledger and was out of phase. Don't re-run it. |
| 2026-09-23 | The leakage guard covers `rec_id` as well as `true_cluster_id` | `rec-12-dup-0` names the entity as plainly as the label does, so leaving it unguarded would let the matching code cheat instead of matching. `AGENTS.md` rule 1 and `tests/test_no_label_leakage.py` now cover both strings; `ingest.py` and `evaluate.py` stay exempt |
| 2026-09-26 | Accept `ingest.cluster_size_distribution` in `ingest.py` | Only ingest/evaluate may group by ground truth (rule 1); profile.py reads it back from metrics.json |
| 2026-09-26 | "Duplicate rate" = duplicate records ÷ total records; "average records per entity" = records ÷ entities | Standard DQ meaning; both reported, under separate names |
| 2026-09-26 | Record-ID format confirmed: `rec-<N>-org` / `rec-<N>-dup-<k>`, `<N>` = entity | Verified by owner in DuckDB: 5,000 rows / 2,000 entities; 0 IDs outside the pattern in the raw CSV; exactly one `-org` per entity; `true_cluster_id` matches `<N>` in all rows |
| 2026-09-27 | Dependency pins accepted as installed on 2026-09-22 | `pandas==2.3.3`, `duckdb==1.5.5`, `splink==4.0.17`, `recordlinkage==0.16`, `PyYAML==6.0.3`, `pytest==9.1.1`. Splink v4 API only |
| 2026-09-27 | Ingest constants (`RANDOM_SEED`, `LAST_UPDATED_REFERENCE_DATE`, 3-year window) stay in `src/ingest.py` | They aren't DQ, blocking or survivorship rules, which is what the config rule covers |
| 2026-09-27 | Keep `data/raw/febrl3.csv` tracked in git | Makes the input inspectable on GitHub; `.gitattributes` keeps it byte-identical across clones |
| 2026-09-27 | One pull request per phase | Gives a diff to review against the roadmap §10.4 checklist |
| 2026-09-27 | The problems list lives in `reports/problems_observed.md`; `profile.py` embeds it verbatim at the end of `profile.md` | `profile.md` is regenerated on every run, so any hand edit to it was lost. The owner edits only the separate file; the generated report still has the "Problems observed" section the roadmap §5 deliverable asks for. `[TBD]` if the file is missing |
| 2026-09-27 | Rules use **named check types**, not raw SQL and not Python callables | `{type: in_set, values: [...]}` reads as a rule rather than as code, keeps config out of the SQL parser, and still means a new rule needs no code change. A new *kind* of check does, which is the intended trade |
| 2026-09-27 | The agent scaffolds Phase 2, the owner authors the rules | Engine, check types, transforms and tests from the agent; `config/dq_rules.yaml` content and `RULEBOOK.md` prose from the owner (`AGENTS.md` hard rule 5) |
| 2026-09-29 | Matching eligibility uses three identity features | Primary set: surname, date of birth and postcode. `soc_sec_id` replaces one missing or invalid primary feature. Given name is optional supporting evidence. A DOB that fails strict `%Y%m%d` calendar parsing is unavailable but remains preserved and flagged. Counts under this rule are `[TBD]` until produced by the pipeline in a run. |
| 2026-09-29 | Age-based review bands are under 18 and 100+ | Route minors to a different, age-appropriate consent and identity-verification path; do not treat minority itself as invalid or suspicious. Route age 100+ to enhanced review because it is statistically exceptional, without inferring death, fraud or staleness. Project counts are `[TBD]` until produced by the pipeline in a run. The precise business domain, review workflow and effect on matching remain open. |
| 2026-09-29 | Evidence accepted for the minor-review pathway | Accept a birth certificate/extract, current student card, or recent school-principal letter containing name, residential address and attendance information. If unavailable, use a documented referee process appropriate to the circumstances. Exclude vaccination records from identity verification to avoid collecting unnecessary health information. |
| 2026-09-29 | Invalid state codes are flagged in raw data and corrected through explicit mappings | Preserve the source value, flag it in the raw DQ pass, and map only these owner-approved values during standardization: `nws/nsq/nss/nxw/nhw/nse/nsh/nsy → nsw`; `vci/vid/sic/viv/vix/vkc → vic`; `qdl/qls/qlf/qkd/qle → qld`; `aw/wq/ws → wa`; `ss/as → sa`; `nf → nt`; `sct → act`; `tsa → tas`. The owner judged `as` most likely South Australia and `tsa` most likely Tasmania. The standardized pass should no longer flag these mapped values, while the original columns retain the supplied codes. |
| 2026-09-29 | DQ severity follows matching usability | One missing primary feature is a warning; two missing or unusable primary features is an error; impossible DOB is an error and unavailable for matching; raw invalid state is a warning; missing given name is allowed and produces no violation. |
| 2026-09-29 | Name and address text receive representation-only normalization | For `given_name`, `surname`, `address_1`, `address_2` and `suburb`: trim, collapse repeated whitespace and lowercase. Preserve punctuation, word order and spelling unless a later explicit mapping is approved. |
| 2026-09-29 | Invalid DOBs become unavailable in standardized data | Preserve the source DOB; normalize valid `%Y%m%d` dates to `%Y-%m-%d`; set invalid or missing standardized DOBs to NULL; record impossible dates as errors; derive age only from valid standardized dates against a fixed reference date. |
| 2026-09-29 | Postcode and `soc_sec_id` retain only safe representation changes | Trim surrounding whitespace and validate against the observed formats: four digits for postcode and seven for `soc_sec_id`. Preserve and flag invalid source values, make them unavailable for identity matching, and do not remove internal non-digits automatically. |
| 2026-09-29 | Address abbreviations receive explicit contextual expansion | Map whole words `vlge → village`, `locn → location`, `mt → mount`, `hse → house`, `flr → floor`, and `unt → unit`. At the start of an address component map `st → saint`; elsewhere map `st → street`; collapse the exact split `st reet → street`. Do not use unrestricted substring replacement. |
| 2026-09-29 | Non-primary customer fields are optional | Missing `given_name`, `street_number`, `address_1`, `address_2`, `suburb` or `state` remains a profile metric rather than a DQ violation. Supplied values are still subject to validity rules and can provide supporting match evidence. |
| 2026-09-29 | Identifier format errors are separate from record usability | An invalid-format postcode or `soc_sec_id` is an error and becomes unavailable as identity evidence. The composite rule independently determines whether the record still has three usable identity signals. |
| 2026-09-29 | Age calculations use the fixed date 2026-09-22 | Calculate completed age against the same reference date used for synthetic metadata. Do not use the pipeline run date, because review-band membership must be reproducible. |
| 2026-09-29 | Age review runs alongside entity matching | Keep valid DOBs as identity evidence and keep flagged records eligible for matching. Write a separate reference-based review table with `unique_id`, calculated age, fixed calculation date, reason and initial `pending` status. Decide any auto-merge restriction in Phase 5. |
| 2026-09-29 | `metrics.json` is sufficient Phase 2 reporting | Store before/after violation counts under the existing `dq.raw.*` and `dq.std.*` keys. Do not add a separate Markdown DQ report; the readable scorecard belongs to Phase 7. |
| 2026-10-01 | Phase 3 is the current phase | Confirmed in chat after PR #8 merged; `AGENTS.md` now says "Current phase: 3". Items 12 and 13 were both resolved the same day. |
| 2026-10-01 | Records failing DQ-C-004 are included in matching and never auto-merged | Phase 3 does not gate the baseline or blocking on DQ-C-004. Phase 5 routes any pair involving such a record to review; the thresholds decide the rest. |
| 2026-10-01 | `evaluate.py` is created as a stub only | Two signatures with docstrings and `NotImplementedError`; the owner writes the bodies. Pair-table contract: columns `unique_id_l`, `unique_id_r`, canonical (`l < r`), no self-pairs, no duplicates, no ground truth. |
| 2026-10-01 | The roadmap's example rules are the Phase 3 candidates | Baseline variant 1: standardized surname + date of birth + postcode equal. Blocking candidates: same surname; same date of birth; same postcode and first letter of given name. Baseline variants 2–3, the pair-completeness target and the final blocking set stay open (item 17). |

---

## Assumptions recorded in code

Each is a decision the agent made to keep moving. Overrule any of them.

- Source systems are drawn uniformly, so the three systems hold roughly a third
  of the records each. Real systems are rarely balanced; if you want the
  survivorship story in Phase 6 to be more realistic, an uneven split would
  reflect that better.
- `last_updated` is uniform over the 3 years to `LAST_UPDATED_REFERENCE_DATE`,
  with no correlation to `source_system` or to whether a record is an original
  or a duplicate.
- `reports/metrics.json` keys are namespaced by stage, e.g. `ingest.record_count`.

Phase 2 (`src/dq_rules.py`, `src/standardize.py`):

- **NULL passes every check except `not_null` and `present`.** A missing value is
  one completeness violation, not one for every validity rule that reads the
  field. A field is mandatory only if you give it a `not_null` or `present` rule.
- **The DQ stage never changes data.** It records the record, rule, field,
  dimension, severity and offending value; no row is dropped and no value is
  corrected. Correction is standardization, and it is opt-in per field.
- **Two violations tables, not one:** `dq_violations_raw` and
  `dq_violations_std`, one per pass. The roadmap names a single `dq_violations`
  table, but one table per pass keeps the before/after counts side by side
  without either overwriting the other (architecture rule 1).
- **In the cleaned pass a rule reads `<field>_std` when that column exists**, so
  the same rule id gives the before and after number for the same field.
- `std_customers` carries `unique_id`, the ten source fields and the two
  synthetic columns — **not** the ground-truth columns, which stay in
  `raw_customers` for `evaluate.py` to join back on `unique_id` (hard rule 1).
- `in_set` compares case-insensitively and ignores surrounding space unless a
  rule sets `case_sensitive: true`; the data is lower-case today, so this only
  decides what happens if that changes.
- `normalize_date` uses `on_error: null` for DOB. The original source column and
  raw violation preserve the evidence, while the standardized NULL ensures an
  impossible date cannot contribute matching evidence. It parses strictly: only a
  value exactly in `from_format` becomes a date.
- `replace_words` matches whole words and applies its mapping in the order
  written, so the output stays reproducible (architecture rule 4).

Phase 3 (`src/pairs.py`, `src/baseline.py`, `src/blocking.py`):

- **Missing never equals missing.** A NULL key never matches another NULL, and an
  empty string is folded into NULL, so two records that both lack a postcode are
  not "the same postcode". SQL already treats NULL this way; the empty string rule
  was approved by the owner on 2026-10-02.
- **One table per variant or rule,** named `baseline_pairs_<id>` and
  `blocking_pairs_<id>`, plus `blocking_pairs_union`. Each stage owns its whole
  table-name prefix and drops every table under it before rewriting, so a removed or
  renamed rule leaves nothing stale; it does the same for its `baseline.*` or
  `blocking.*` metrics. The id `union` is reserved. Validation runs before anything
  is dropped, so a config error leaves the previous output intact.
- **The stages refuse to run on flagged values** that are still present in a column a
  rule reads. The approved matching-input stage masks these values as NULL;
  the guard rejects any that remain present.
- **Baseline `match_on` takes whole columns only;** prefix keys are a blocking
  device. Blocking keys may be a column or `{field, prefix: n}`.
- **Counts are label-free.** `baseline.matched_pairs_by_variant`, the `blocking.*`
  candidate counts and the reduction ratios need no ground truth. Precision, recall,
  F1 and pair completeness are now computed by `evaluate.py` and persisted by
  the pipeline evaluation stage.

Phase 4 (`src/model.py`):

- **In `run_pipeline.py` since 2026-10-14**, between blocking and evaluation, with a
  `model_report` stage after evaluation. `tests/test_raw_untouched.py` now redirects the
  model JSON, chart directory and report paths to its temporary directory and has one
  new test that checks the project's copies are untouched. The two existing guard tests
  were not changed. `model.run` resolves its output paths at call time so the redirect
  works.
- **The model scores exactly Phase 3's candidate pairs.** The approved
  `config/blocking.yaml` rules become Splink's `blocking_rules_to_generate_predictions`
  (`link_type="dedupe_only"`), and the stage refuses to write anything unless the scored
  pairs equal `blocking_pairs_union`. A smoke run with a throwaway configuration over
  a copy of the real database passed that check; none of its output was kept.
- **An empty string is read as missing** in the Splink input, as in Phase 3, so two
  blanks never agree. No empty string exists in `matching_customers` today (checked
  2026-10-03), so this changes nothing yet.
- **Only the columns `config/model.yaml` names go to Splink,** plus `unique_id`. The
  input has no ground-truth column by construction, and the allowlist keeps it so.
- **Splink's defaults for everything the config does not name,** including
  `fix_u_probabilities=True`, `fix_m_probabilities=False` and
  `fix_probability_two_random_records_match=False` in EM, and `estimate_without_term_frequencies=False`.
  The prior is set once from the deterministic rules and is not overwritten by EM.
- **Splink runs on one DuckDB thread.** With several, EM ended in a different last bit
  on every run on the real data (differences of about 1e-15), which breaks
  architecture rule 4. The `linker_uid` that Splink stamps into the saved JSON is also
  pinned (`mdm_phase4`), because it is random otherwise. With both, two runs gave
  byte-identical model JSON and predictions on the real data, in one process and across
  processes. On the toy test data the term-frequency chart differed between runs, because
  Splink picks among equally frequent values in an unstable order; on the real data it
  was byte-identical across two full pipeline runs, but that is not guaranteed.
- **A level that training never observed is reported, not refused.** Splink only warns,
  then scores with a default value for it. The stage lists those levels under
  `model.untrained_levels` in `reports/metrics.json`; read it after every training run.
- **Reporting thresholds use `>=`.** `model_pairs_<id>` holds the pairs with
  `match_probability` at or above the value. The boundary rule for the Phase 5
  thresholds is a separate decision.
- **Output locations:** tables `model_predictions` and `model_pairs_<id>` (the stage owns
  the whole `model_` prefix and drops it before rewriting, like blocking);
  `models/splink_model.json`; `reports/model_charts/*.html`; metrics under `model.`.
  `retain_intermediate_calculation_columns` is on so the waterfall chart works.
- **`pairs.parse_key` names the wrong table in one error message.** It says a missing
  key is not a column of `std_customers` even when the stage reads `matching_customers`.
  It is Phase 3 code, so it was left alone.


### Resolved history: item 8 and item 15

The following historical questions are resolved by the 2026-10-02 matching-input
decision above. Their former "still open" statements describe the earlier state.

### 8. Every Phase 2 rule, and which fields are mandatory — settled; one piece belongs to Phase 3

Discussion on 2026-09-28: first define what "usable" means for this project
(retained for identity resolution, eligible for automatic matching, or ready for
a business use such as mailing). These need not share mandatory fields. The
policy was selected on 2026-09-29, below.

Working definition from the owner on 2026-09-29: a usable customer record must
contain enough information to clearly identify and differentiate a unique
customer, without relying on unnecessary features that make identification more
burdensome. The owner's decision below turns this into the executable rule:
usability is admission to matching, and the minimum is three independent
identity signals.

Owner decision on 2026-09-29: a missing `given_name` does not by itself make a
record ineligible for matching. A record containing surname, date of birth and
postcode is considered to have useful identifying evidence. `given_name` is not
therefore a mandatory field, but remains optional supporting evidence. The
minimum set is the three primary features `surname`, `date_of_birth` and
`postcode`; `soc_sec_id` may replace one missing primary feature. Because one
secondary feature cannot replace two missing primary features, a record with two
missing primary features is ineligible under this rule. An impossible date of
birth counts as unavailable in the same way as a missing value: preserve and
flag the source value, but exclude it from identity evidence.

*Status, reconciled 2026-10-01.* The rules are written. `config/dq_rules.yaml`
holds DQ-C-001 to DQ-C-004 and DQ-V-001 to DQ-V-004: each condition is flagged by
its own rule, and DQ-C-004 decides record-level eligibility. The rest of the
policy is recorded under Decided (matching eligibility, severity, optional
fields, identifier errors). The starting material was P1–P8 in
`reports/problems_observed.md`.

*Still open, and not needed to close Phase 2:* the exact treatment of a record
that fails DQ-C-004. Phase 3 has to say what the matching input does with it:
excluded from candidate pairs, kept but never auto-merged, or routed to review.
It is listed in `WORKING-PLAN.md` as a Phase 3 input and is now item 15.

*Assumed:* nothing. DQ-C-004 only flags the record; it stays in `std_customers`
and nothing downstream drops it.

### 15. What goes into the matching input, and what happens to ineligible records? — mostly resolved; one piece still open

*Raised by the agent, 2026-10-01; carries over the open part of item 8.* Matching
reads `std_customers`. In that table an impossible or missing DOB is already NULL
in `date_of_birth_std`, but an invalid `postcode` or `soc_sec_id` keeps its
source string and is only *flagged* in `dq_violations_std`; `dq.std.violations_by_rule`
in `reports/metrics.json` shows how many of each the last run found. A flag alone
must not become a valid match input (`WORKING-PLAN.md`, Phase 3).

The questions were: which `std_customers` columns the rules may read, what to do
with a record that fails DQ-C-004, and whether the three-signal rule also gates
blocking.

**Answered 2026-10-01:** a record that fails DQ-C-004 is *included* and never
auto-merged. Phase 3 does not gate the baseline or blocking on it; Phase 5 routes
any pair involving such a record to review (see Decided). The columns are the
`<field>_std` columns that the owner's adopted rules name (item 17).

**Still open: how a flagged-invalid value becomes unavailable.** The settled
postcode and identifier policy says a value that fails its observed format is
"unavailable for identity matching", but nothing in the std table makes it so: an
invalid postcode or `soc_sec_id` keeps its string and is only flagged. So the
Phase 3 stages *refuse to run* if a validity violation exists on a column a rule
reads (`pairs.assert_inputs_usable`), rather than choose a mechanism for you.
Options when it matters: null such values in the std table (a standardization
step), or null them in a separate matching-input step. The refusal did not
trigger on the current data.

*Assumed:* a NULL never equals another NULL, and an empty string counts as
missing, so two blank values are not evidence. DQ-C-004 stays flag-only inside
Phase 3, and every record stays in `std_customers`.
