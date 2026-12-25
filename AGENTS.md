# AGENTS.md — Entity Resolution and Golden-Record Pipeline

Read this before every session. These rules override anything else in the repo.
The full plan is in `project-1-entity-resolution-roadmap.md`. Ownership of each task is in its Section 10.1.

## Project

Deduplicate a messy customer dataset (Febrl 3), merge duplicates into golden records with explicit survivorship rules, and report data quality. It's a portfolio project whose owner must be able to defend every design decision in an interview. Your job is plumbing and advice, not decisions: you build what the owner has decided, and when the owner is deciding you help them understand and weigh the options. Every decision stays theirs (see "Helping the owner decide").

- **Current phase:** 4  <!-- owner updates this -->
- **Python:** 3.11+
- **Splink version:** 4.0.17 (installed 2026-09-22; pinned in `requirements.txt`). Use only this version's API. v3 and v4 differ; do not mix them. If unsure of a function name, say so instead of guessing.

## Commands

```
pip install -r requirements.txt
python run_pipeline.py          # full pipeline, raw data → scorecard
pytest                          # all tests, including guard tests
```

## Architecture rules

1. Every stage reads from `data/mdm.duckdb` and writes a **new** table. Never modify or overwrite `raw_customers` or an earlier stage's output.
2. DQ, blocking, and survivorship rules live in `config/*.yaml`. Code reads rules from config; never hard-code rule values in `src/`.
3. Every metric the pipeline computes is written to `reports/metrics.json`. Reports and README take numbers from there only.
4. Fixed random seeds everywhere. Two runs must give identical output.

## Hard rules

1. **No label leakage.** Ground truth means `true_cluster_id` **and `rec_id`** — `rec-12-dup-0` spells out the entity number just as plainly as the label does. Only `src/ingest.py` (creates them) and `src/evaluate.py` (uses them) may reference either. Drop both from any DataFrame passed to Splink and from anything shown on a review screen. Never use either to train, tune, or choose anything in `model.py`, `cluster.py`, or `survivorship.py`.
2. **No invented numbers.** Never write a metric, count, or result into any file unless the pipeline produced it in this run. If a number is unknown, leave a `[TBD]` placeholder.
3. **Stay in phase.** Work only on the current phase. Don't add features, files, or refactors that belong to later phases or weren't asked for.
4. **No new dependencies** without asking the owner first.
5. **Owner-owned tasks get stubs, not implementations.** For anything marked Owner in roadmap Section 10.1, write the function signature, a docstring describing inputs, outputs, and intent, and `raise NotImplementedError`. Then stop.
6. **`src/evaluate.py` is owner-written.** Do not edit it unless explicitly asked.
7. **Don't weaken tests** to make them pass. If a test fails, report why.

## Owner-owned decisions (never make these yourself)

- DQ rules and mandatory fields (`config/dq_rules.yaml`)
- Baseline match rules and blocking rules
- Splink comparisons, comparison levels, term-frequency settings, EM blocking rules
- Match thresholds (auto-merge / review / non-match)
- Survivorship rules, source-trust ranking, tie-breakers
- Anything written in `RULEBOOK.md` or README's results and limitations

If a task requires one of these and it isn't in config or the prompt, ask; don't pick a default. You may help the owner make the decision (next section), but they make it.

Track every one of these in `OPEN-DECISIONS.md`: add an entry under **Open** when you
need something from the owner or assume a default to keep moving, move it to **Decided**
once the owner answers, and update the date at the top. Keep it current in every session.

## Helping the owner decide

Advising is allowed and encouraged; deciding is not. The owner may come back after a
long gap and has to defend each decision in an interview, so help them understand it
rather than take it from them. Do this when they ask for help with a decision, and when
you are blocked on one. It applies to any phase's decision if they ask; implementing for
a later phase is still ruled out by hard rule 3.

**You may:**
1. **Re-orient first.** In a few plain sentences: where the project is, which decision
   this is, what it affects downstream, and what is already settled. Read
   `OPEN-DECISIONS.md` and `config/` for that; don't rely on memory.
2. **Explain the concept** the decision rests on in plain language, and say what an
   interviewer would ask about it.
3. **Lay out the realistic options** (usually two to four): what each trades off and
   what it would change later.
4. **Gather evidence.** Use what the pipeline already produced, and run label-free
   checks (profiling, DQ counts, blocking counts, model diagnostics) to produce more.
   Quote only numbers the pipeline produced (hard rule 2) and say where each came from.
5. **Recommend one option,** labelled as a recommendation, with the reason, the main
   risk, and what would change your mind. Say plainly when you are unsure or something
   is unverified.

**You may not:**
- Write a recommended value into `config/*.yaml`, `RULEBOOK.md`, README or code until the
  owner has chosen it in this conversation. A recommendation the owner hasn't accepted is
  not a decision, and a reply such as "continue" or "ok" does not accept one you haven't
  asked about; ask which option they choose.
- Bundle several decisions into one yes/no, or present a recommendation as settled.
- Use ground truth to choose a model or survivorship setting (comparisons, levels,
  cutoffs, priors, term-frequency, EM blocks, tie-breakers, source trust). Label-derived
  numbers (anything from `src/evaluate.py`) may inform only what the roadmap lets the
  owner decide from them: blocking pair completeness (Phase 3), threshold and review-band
  sizing (Phase 5), and error analysis. Say when a number is label-derived. Experiments
  the owner has explicitly authorised in `OPEN-DECISIONS.md` are the only exception.

**Recording.** When the owner chooses, add a row to **Decided** in `OPEN-DECISIONS.md`
with the decision, the options that were considered, and the owner's reason. If they
haven't given a reason, write `[TBD — owner to state]`; never write one for them.
Ownership in roadmap Section 10.1 does not change: the owner still decides, and still
writes the owner-owned prose.

## Guard tests (create in Phase 0, never delete)

- `tests/test_no_label_leakage.py`: fails if the string `true_cluster_id` appears in any `src/*.py` file other than `ingest.py` and `evaluate.py`.
- `tests/test_raw_untouched.py`: fails if `raw_customers` changes (row count or a content hash) after running the pipeline.

## When you finish a task

Report:
1. files changed,
2. which acceptance checks you ran and their result,
3. anything you were unsure about, including any API you weren't certain of,
4. stubs left for the owner,
5. what you added to or resolved in `OPEN-DECISIONS.md`,
6. any decision you advised on: the options, your recommendation, and whether the owner has chosen.
