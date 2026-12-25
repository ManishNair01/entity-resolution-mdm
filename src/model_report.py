"""Phase 4 report: `reports/model_evaluation.md`.

Every number comes from `reports/metrics.json` (AGENTS.md architecture rule 3); this
module computes nothing from the database and reads no label. The error analysis is
the owner's prose: it lives in `reports/model_error_analysis.md` and is embedded
verbatim, so regenerating this report can never erase it. If that file is missing the
section is `[TBD]`, the same way `profile.md` treats `problems_observed.md`.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from src import profile
from src.dq_rules import PROJECT_ROOT

REPORT_PATH = PROJECT_ROOT / "reports" / "model_evaluation.md"
ANALYSIS_PATH = PROJECT_ROOT / "reports" / "model_error_analysis.md"
COUNT_COLUMNS = ("true_positives", "false_positives", "false_negatives")


def _ratio(value: float | None) -> str:
    return "undefined" if value is None else f"{value:.4f}"


def _metrics_row(label: str, extra: str, scores: dict[str, Any]) -> str:
    counts = " | ".join(f"{scores[column]:,}" for column in COUNT_COLUMNS)
    ratios = " | ".join(_ratio(scores[column]) for column in ("precision", "recall", "f1"))
    return f"| {label} | {extra} | {counts} | {ratios} |"


def _table(title: str, first: str, second: str, rows: list[str]) -> list[str]:
    return [
        f"### {title}",
        "",
        f"| {first} | {second} | True positives | False positives | False negatives | Precision | Recall | F1 |",
        "|---|---|---|---|---|---|---|---|",
        *rows,
        "",
    ]


def _analysis_section(analysis_text: str | None) -> str:
    """Owner's error analysis, embedded verbatim; `[TBD]` if it hasn't been written."""
    if analysis_text is None or not analysis_text.strip():
        return "## Error analysis\n\n[TBD]\n"
    text = analysis_text.replace("\r\n", "\n").strip()
    if not text.startswith("## "):
        text = "## Error analysis\n\n" + text
    note = (
        "<!-- Embedded from reports/model_error_analysis.md (owner-written). "
        "Edit that file, not this section: this report is regenerated on every run. -->"
    )
    return f"{note}\n\n{text}\n"


def format_report(metrics: dict[str, Any], analysis_text: str | None = None) -> str:
    """Render the report from `metrics` (the contents of `reports/metrics.json`)."""
    if "model.pairwise_metrics_by_threshold" not in metrics:
        return (
            "# Phase 4 — model evaluation\n\n"
            "[TBD] — `reports/metrics.json` has no model results yet; run the pipeline "
            "(`python run_pipeline.py`).\n"
        )
    thresholds = metrics["model.pairwise_metrics_by_threshold"]
    predicted = metrics["model.predicted_pairs_by_threshold"]
    baseline = metrics.get("baseline.pairwise_metrics_by_variant", {})
    matched = metrics.get("baseline.matched_pairs_by_variant", {})
    untrained = metrics.get("model.untrained_levels", [])

    lines = [
        "# Phase 4 — model evaluation",
        "",
        "All numbers below come from `reports/metrics.json`, written by the pipeline. "
        "Precision, recall and F1 are pairwise and use the same scope as the Phase 3 "
        "baseline: every true duplicate pair among all raw records is a possible hit, "
        "including pairs that blocking never produced. Undefined means a zero denominator.",
        "",
        "## Model",
        "",
        f"- Records scored: {metrics['model.record_count']:,}; candidate pairs scored: "
        f"{metrics['model.scored_pairs']:,} (exactly the approved Phase 3 blocking union).",
        f"- Compared fields: {metrics['model.comparison_count']}; term-frequency adjustment on: "
        f"{', '.join(metrics['model.term_frequency_fields']) or 'none'}.",
        f"- Estimated probability that two random records match: "
        f"{metrics['model.prior_probability_two_random_records_match']:.6g}, from the "
        f"owner's stated assumed recall of {metrics['model.assumed_prior_recall']} for the "
        "prior's deterministic rule.",
        f"- u-probabilities from up to {metrics['model.u_sampling_max_pairs']:,} random pairs, "
        f"seed {metrics['model.u_sampling_seed']}; EM blocking rules: "
        f"{', '.join(metrics['model.em_blocking_rule_ids'])}.",
        f"- Ceiling on recall from blocking (pair completeness of the union): "
        f"{_ratio(metrics.get('blocking.union_pair_completeness'))}.",
        "",
        "## Precision and recall by threshold",
        "",
        "A pair is declared a match when its match probability is at or above the threshold. "
        "These are reporting points, not the Phase 5 decision thresholds.",
        "",
    ]
    lines += _table(
        "Splink model",
        "Threshold",
        "Declared matches",
        [
            _metrics_row(threshold_id, f"{predicted[threshold_id]:,}", scores)
            for threshold_id, scores in thresholds.items()
        ],
    )
    if baseline:
        lines += _table(
            "Phase 3 deterministic baseline",
            "Variant",
            "Declared matches",
            [
                _metrics_row(variant_id, f"{matched[variant_id]:,}", scores)
                for variant_id, scores in baseline.items()
            ],
        )
        best_model = max(thresholds.items(), key=lambda item: item[1]["f1"] or 0.0)
        best_baseline = max(baseline.items(), key=lambda item: item[1]["f1"] or 0.0)
        higher = (best_model[1]["f1"] or 0.0) > (best_baseline[1]["f1"] or 0.0)
        lines += [
            "### Comparison",
            "",
            f"The highest model F1 among the reported thresholds is {_ratio(best_model[1]['f1'])} "
            f"(`{best_model[0]}`). The highest baseline F1 is {_ratio(best_baseline[1]['f1'])} "
            f"(`{best_baseline[0]}`). The model's best F1 is "
            f"{'higher' if higher else 'not higher'} than the baseline's best.",
            "",
        ]
    lines += [
        "## Training diagnostics",
        "",
        f"- Saved model reproduces its stored predictions: same candidate pairs = "
        f"{metrics['model.saved_model_same_pairs']}; largest difference in match probability = "
        f"{metrics['model.saved_model_max_probability_difference']}.",
        "- Comparison levels whose m or u probability was never estimated (scored with a "
        "default value instead): "
        + ("none." if not untrained else "; ".join(f"`{level}`" for level in untrained) + "."),
        f"- Charts: {', '.join(f'`reports/model_charts/{name}`' for name in metrics['model.charts'])}.",
        "",
        _analysis_section(analysis_text),
    ]
    return "\n".join(lines)


def load_analysis(path: Path | str | None = None) -> str | None:
    """Read the owner's error analysis, or return None if it doesn't exist yet."""
    path = Path(path) if path is not None else ANALYSIS_PATH
    return path.read_text(encoding="utf-8") if path.exists() else None


def run(db_path: Path | str | None = None) -> dict:
    """Write `reports/model_evaluation.md` from `reports/metrics.json`. Adds no metrics.

    `db_path` is accepted so the stage fits the pipeline's signature; it is not read.
    """
    metrics = profile.load_existing_metrics()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(format_report(metrics, load_analysis()), encoding="utf-8")
    return {}


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
    print(f"wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
