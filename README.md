# Entity Resolution and Golden-Record Pipeline

Customer records entered by different people, at different times, in different
systems: the same person appears several times with typos, missing fields, and
inconsistent formatting. This project measures how bad the data is, finds the
records that refer to the same person, and merges each group into one trusted
**golden record** built by explicit, documented rules — the core loop of Master
Data Management.

Built on [Febrl 3](https://recordlinkage.readthedocs.io/) (5,000 synthetic
Australian person records over 2,000 true entities), with
[Splink](https://moj-analytical-services.github.io/splink/) for probabilistic
matching (planned, Phase 4) and DuckDB for storage.

> **Status: Phases 0-3 done (profiling, data quality, standardization, baseline
> and blocking). Phase 4 (probabilistic matching) is next and not started, so
> probabilistic matching and golden records are not built yet.** The
> plan is in [`project-1-entity-resolution-roadmap.md`](project-1-entity-resolution-roadmap.md);
> the rules are written in plain English in [`RULEBOOK.md`](RULEBOOK.md).

## Results

Measured by `python run_pipeline.py` on Febrl 3. There are 12,497,500 possible
record pairs, and 6,538 of them are true duplicates.

**Deterministic baseline** (two records match when every listed field is equal):

| Fields that must match | Precision | Recall | F1 |
|---|---|---|---|
| Surname, date of birth, postcode | 100% | 37.1% | 0.54 |
| Surname, date of birth | 100% | 47.5% | 0.64 |
| Date of birth, postcode | 100% | 66.4% | 0.80 |

Exact rules make no false matches here, but miss at least a third of the
duplicates. That is the gap probabilistic matching has to close.

**Blocking** (which pairs are worth comparing at all), union of four rules:

| Measure | Result |
|---|---|
| Candidate pairs | 41,057 |
| Comparisons avoided (reduction ratio) | 99.67% |
| True duplicate pairs kept (pair completeness) | 99.59%, against a 99% target |

**Limits**

- Febrl 3 is synthetic, so these figures don't show how the rules would do on
  real customer data.
- There is no held-out set: the blocking rules were chosen after seeing pair
  completeness on all 5,000 records.
- 1,279 records (26%) are flagged as aged 100 or over at the fixed reference
  date. How the synthetic birth dates were generated is the likely cause; this
  has not been confirmed.

## How to run

```bash
python -m venv .venv
pip install -r requirements.txt
python run_pipeline.py    # raw data -> scorecard
pytest                    # unit tests and guard tests
```

Requires Python 3.11+. Every stage reads from `data/mdm.duckdb` and writes a new
table, so each step is inspectable and the whole run is reproducible from a fixed
seed.

## Notes on the data

Febrl 3 is synthetic, and it carries no source system or timestamp. The
`source_system` and `last_updated` columns this pipeline uses for survivorship
are generated, not real — see `src/ingest.py`.

The age-review bands are a policy demonstration on synthetic data, not evidence
of unusual ages in a real customer population. Keep the fixed reference date
2026-09-22 and the existing bands; minor routing is covered by unit tests.
Missing values display as `[Missing]` where rendered; stored values remain NULL.
