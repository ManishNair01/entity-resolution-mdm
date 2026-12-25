"""Phase 4 report: it renders what `metrics.json` holds, and nothing else.

The metrics below are invented for the test, with values chosen to be easy to spot in
the output. Real results come from the pipeline.
"""

from __future__ import annotations

import json

from src import model_report

SCORES = {"true_positives": 7, "false_positives": 3, "false_negatives": 5,
          "precision": 0.7, "recall": 0.5833333, "f1": 0.6363636}
BETTER = {"true_positives": 9, "false_positives": 1, "false_negatives": 3,
          "precision": 0.9, "recall": 0.75, "f1": 0.8181818}
EMPTY = {"true_positives": 0, "false_positives": 0, "false_negatives": 12,
         "precision": None, "recall": 0.0, "f1": 0.0}


def metrics(**overrides):
    base = {
        "model.record_count": 5000,
        "model.scored_pairs": 41057,
        "model.comparison_count": 5,
        "model.term_frequency_fields": ["surname_std"],
        "model.prior_probability_two_random_records_match": 0.000388,
        "model.assumed_prior_recall": 0.4,
        "model.u_sampling_max_pairs": 1000000,
        "model.u_sampling_seed": 42,
        "model.em_blocking_rule_ids": ["dob", "surname"],
        "model.untrained_levels": [],
        "model.saved_model_same_pairs": True,
        "model.saved_model_max_probability_difference": 0.0,
        "model.charts": ["match_weights.html"],
        "model.predicted_pairs_by_threshold": {"p50": 11, "p99": 10},
        "model.pairwise_metrics_by_threshold": {"p50": SCORES, "p99": BETTER},
        "baseline.matched_pairs_by_variant": {"v1": 8},
        "baseline.pairwise_metrics_by_variant": {"v1": SCORES},
        "blocking.union_pair_completeness": 0.9958,
    }
    base.update(overrides)
    return base


def test_without_model_results_the_report_says_tbd_instead_of_inventing_numbers():
    text = model_report.format_report({"baseline.variant_count": 3})
    assert "[TBD]" in text and "|" not in text


def test_every_threshold_and_variant_appears_with_its_metrics_and_counts():
    text = model_report.format_report(metrics())
    assert "| p50 | 11 | 7 | 3 | 5 | 0.7000 | 0.5833 | 0.6364 |" in text
    assert "| p99 | 10 | 9 | 1 | 3 | 0.9000 | 0.7500 | 0.8182 |" in text
    assert "| v1 | 8 | 7 | 3 | 5 | 0.7000 | 0.5833 | 0.6364 |" in text
    assert "0.9958" in text and "41,057" in text and "0.4" in text and "seed 42" in text


def test_the_comparison_states_the_direction_and_does_not_assume_the_model_wins():
    higher = model_report.format_report(metrics())
    assert "is higher than the baseline's best" in higher
    assert "`p99`" in higher and "`v1`" in higher

    lower = model_report.format_report(
        metrics(**{"model.pairwise_metrics_by_threshold": {"p50": SCORES, "p99": EMPTY}})
    )
    assert "is not higher than the baseline's best" in lower
    assert "undefined" in lower  # EMPTY.precision is None, never rendered as a number


def test_untrained_levels_and_the_reproducibility_check_are_surfaced():
    text = model_report.format_report(
        metrics(**{"model.untrained_levels": ["surname_std: Jaro-Winkler distance of surname_std >= 0.85"],
                   "model.saved_model_same_pairs": False})
    )
    assert "`surname_std: Jaro-Winkler distance of surname_std >= 0.85`" in text
    assert "same candidate pairs = False" in text


def test_the_error_analysis_is_embedded_verbatim_or_marked_tbd():
    missing = model_report.format_report(metrics())
    assert missing.rstrip().endswith("## Error analysis\n\n[TBD]")

    prose = "The false positive shared surname and DOB.\r\n\r\nSecond paragraph."
    text = model_report.format_report(metrics(), prose)
    assert "## Error analysis" in text
    assert "The false positive shared surname and DOB.\n\nSecond paragraph." in text
    assert "[TBD]" not in text

    own_heading = model_report.format_report(metrics(), "## Error analysis\n\nMine.")
    assert own_heading.count("## Error analysis") == 1


def test_run_writes_the_report_from_the_metrics_file_and_adds_no_metrics(tmp_path, monkeypatch):
    from src import ingest

    monkeypatch.setattr(ingest, "METRICS_PATH", tmp_path / "metrics.json")
    monkeypatch.setattr(model_report, "REPORT_PATH", tmp_path / "out" / "model_evaluation.md")
    monkeypatch.setattr(model_report, "ANALYSIS_PATH", tmp_path / "analysis.md")
    (tmp_path / "metrics.json").write_text(json.dumps(metrics()), encoding="utf-8")
    (tmp_path / "analysis.md").write_text("Owner wrote this.", encoding="utf-8")

    assert model_report.run() == {}
    written = (tmp_path / "out" / "model_evaluation.md").read_text(encoding="utf-8")
    assert "| p50 | 11 |" in written and "Owner wrote this." in written
    assert json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8")) == metrics()
