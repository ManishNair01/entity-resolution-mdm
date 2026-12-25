"""Phase 4 — probabilistic matching (Fellegi-Sunter) with Splink 4.0.17.

This module is wiring. Every modeling choice — which fields are compared, the
levels of each comparison, term-frequency adjustments, the prior's rules and assumed
recall, the u-sampling size and seed, the EM blocking rules, the reporting
thresholds — is read from `config/model.yaml`, and the stage refuses to run while
any of them is empty (AGENTS.md architecture rule 2; OPEN-DECISIONS.md item 18).

What `run` does, in order:

1. Load `matching_customers` (label-free by construction) into an in-memory DuckDB
   that Splink owns, so Splink's scratch tables never touch `data/mdm.duckdb`. Only
   the columns the configuration names are passed, and an empty string becomes NULL
   so a blank can never agree with a blank (the Phase 3 convention).
2. Train with no labels, in the roadmap's order: the prior probability that two
   random records match, u-probabilities by random sampling, then m-probabilities by
   EM, once per configured blocking rule.
3. Score the pairs produced by the approved Phase 3 blocking rules
   (`config/blocking.yaml`) and require that they are exactly the pairs in
   `blocking_pairs_union`.
4. Only then replace this stage's earlier output: `model_predictions`, one
   `model_pairs_<id>` table per reporting threshold (canonical pairs, the contract in
   `src/pairs.py`), the saved model JSON, the charts and the `model.*` metrics.

Scoring against ground truth is `src/evaluate.py`'s job and is not done here: the
`model_pairs_<id>` tables are what it scores. Nothing in this module may read a
label (AGENTS.md hard rule 1).

Splink 4.0.17 calls used, each checked against the installed package on 2026-10-03:
`Linker(df, settings, DuckDBAPI())`; `SettingsCreator`; `CustomComparison` with the
`splink.comparison_level_library` classes; `block_on` and `ColumnExpression.substr`;
`linker.training.estimate_probability_two_random_records_match(rules, recall)`,
`.estimate_u_using_random_sampling(max_pairs, seed)` and
`.estimate_parameters_using_expectation_maximisation(blocking_rule)`;
`linker.inference.predict()`; `linker.misc.save_model_to_json(path, overwrite)`; and
`linker.visualisations.{match_weights_chart, m_u_parameters_chart,
parameter_estimate_comparisons_chart, tf_adjustment_chart, match_weights_histogram,
waterfall_chart}`. Everything not named in `config/model.yaml` takes Splink's own
default (for example `fix_u_probabilities=True` during EM).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import splink.comparison_level_library as cll
from splink import ColumnExpression, DuckDBAPI, Linker, SettingsCreator, block_on
from splink.comparison_library import CustomComparison

from src import blocking, pairs
from src.dq_rules import PROJECT_ROOT, table_columns
from src.ingest import DEFAULT_DB_PATH, remove_metrics, write_metrics

CONFIG_PATH = PROJECT_ROOT / "config" / "model.yaml"
SOURCE_TABLE = "matching_customers"
TABLE_PREFIX = "model_"
PREDICTIONS_TABLE = f"{TABLE_PREFIX}predictions"
PAIRS_PREFIX = f"{TABLE_PREFIX}pairs_"
METRIC_PREFIX = "model."
MODEL_JSON_PATH = PROJECT_ROOT / "models" / "splink_model.json"
CHARTS_DIR = PROJECT_ROOT / "reports" / "model_charts"
LINKER_UID = "mdm_phase4"

Key = tuple[str, "int | None"]

# level type -> (Splink class, required parameters, optional parameters). The
# parameter names are Splink's own, so config/model.yaml reads like Splink's docs.
LEVEL_TYPES: dict[str, tuple[type, tuple[str, ...], tuple[str, ...]]] = {
    "null_level": (cll.NullLevel, (), ()),
    "exact_match": (cll.ExactMatchLevel, (), ("term_frequency_adjustments",)),
    "jaro_winkler": (cll.JaroWinklerLevel, ("distance_threshold",), ()),
    "jaro": (cll.JaroLevel, ("distance_threshold",), ()),
    "jaccard": (cll.JaccardLevel, ("distance_threshold",), ()),
    "levenshtein": (cll.LevenshteinLevel, ("distance_threshold",), ()),
    "damerau_levenshtein": (cll.DamerauLevenshteinLevel, ("distance_threshold",), ()),
    "absolute_date_difference": (
        cll.AbsoluteDateDifferenceLevel,
        ("input_is_string", "threshold", "metric"),
        ("datetime_format",),
    ),
    "else_level": (cll.ElseLevel, (), ()),
}
PARAMETER_TYPES: dict[str, tuple[type | tuple[type, ...], str]] = {
    "distance_threshold": ((int, float), "a number"),
    "threshold": ((int, float), "a number"),
    "term_frequency_adjustments": (bool, "true or false"),
    "input_is_string": (bool, "true or false"),
    "metric": (str, "text"),
    "datetime_format": (str, "text"),
}


@dataclass(frozen=True)
class ModelConfig:
    """`config/model.yaml` after validation. Every field is an owner decision."""

    comparisons: list[tuple[str, list[tuple[str, dict[str, Any]]]]]  # (field, [(type, params)])
    prior_rules: list[tuple[str, list[Key]]]
    recall: float
    max_pairs: float
    seed: int
    convergence: float
    max_iterations: int
    em_rules: list[tuple[str, list[Key]]]
    thresholds: list[tuple[str, float]]

    @property
    def fields(self) -> set[str]:
        """Every column the model reads, whether to compare it or to block on it."""
        keyed = {f for _, keys in self.prior_rules + self.em_rules for f, _ in keys}
        return {f for f, _ in self.comparisons} | keyed

    @property
    def tf_fields(self) -> list[str]:
        """Fields with term-frequency adjustment switched on at some level."""
        return [
            field
            for field, levels in self.comparisons
            if any(params.get("term_frequency_adjustments") for _, params in levels)
        ]


# --- configuration -----------------------------------------------------------


def _section(config: dict, name: str, kind: type) -> Any:
    value = config.get(name)
    if not value:
        raise ValueError(
            f"config/model.yaml: '{name}' is empty. This is an owner decision "
            "(OPEN-DECISIONS.md item 18); the agent does not fill it in."
        )
    if not isinstance(value, kind):
        raise ValueError(f"config/model.yaml: '{name}' must be a {kind.__name__}")
    return value


def _check_keys(section: dict, where: str, allowed: set[str]) -> None:
    unknown = set(section) - allowed
    if unknown:
        raise ValueError(f"{where}: unknown setting(s) {sorted(unknown)}; allowed: {sorted(allowed)}")


def _number(section: dict, where: str, key: str, expect: str, test) -> Any:
    value = section.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not test(value):
        raise ValueError(f"{where}.{key} must be {expect}: {value!r}")
    return value


def _rules(section: Any, where: str, columns: set[str] | None) -> list[tuple[str, list[Key]]]:
    """Parse a list of `{id, description, keys}` rules, the shape blocking.yaml uses."""
    rules = pairs.check_entries(section, where)
    out = []
    for rule in rules:
        if "keys" not in rule:
            raise ValueError(f"{where}: rule {rule['id']!r} is missing keys")
        out.append((rule["id"], pairs.parse_keys(rule["keys"], columns)))
    return out


def _levels(field: str, levels: Any) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(levels, list) or not levels:
        raise ValueError(f"comparison {field!r} needs a non-empty list of levels")
    out = []
    for level in levels:
        kind = level.get("type") if isinstance(level, dict) else None
        if kind not in LEVEL_TYPES:
            hint = " (write null_level, not null)" if kind is None else ""
            raise ValueError(
                f"comparison {field!r}: level type {kind!r} is not one of {sorted(LEVEL_TYPES)}{hint}"
            )
        _, required, optional = LEVEL_TYPES[kind]
        params = {k: v for k, v in level.items() if k != "type"}
        missing = [p for p in required if p not in params]
        unknown = sorted(set(params) - set(required) - set(optional))
        if missing or unknown:
            raise ValueError(
                f"comparison {field!r}, level {kind!r}: missing {missing}, unknown {unknown}"
            )
        for name, value in params.items():
            accepted, described = PARAMETER_TYPES[name]
            if (isinstance(value, bool) and accepted is not bool) or not isinstance(value, accepted):
                raise ValueError(
                    f"comparison {field!r}, level {kind!r}: {name} must be {described}: {value!r}"
                )
        out.append((kind, params))
    return out


def load_config(config_path: Path | str = CONFIG_PATH, columns: set[str] | None = None) -> ModelConfig:
    """Return the validated settings, or raise before any training or table write."""
    config = pairs.load_yaml(config_path)
    _check_keys(config, "config/model.yaml", {"comparisons", "prior", "u_estimation", "em", "thresholds"})
    prior = _section(config, "prior", dict)
    sampling = _section(config, "u_estimation", dict)
    em = _section(config, "em", dict)
    _check_keys(prior, "prior", {"deterministic_rules", "recall"})
    _check_keys(sampling, "u_estimation", {"max_pairs", "seed"})
    _check_keys(em, "em", {"convergence", "max_iterations", "blocking_rules"})

    comparisons = []
    for entry in _section(config, "comparisons", list):
        if not isinstance(entry, dict) or set(entry) != {"field", "levels"}:
            raise ValueError(f"each comparison needs exactly 'field' and 'levels': {entry!r}")
        if not isinstance(entry["field"], str):
            raise ValueError(f"comparison field must be a column name: {entry['field']!r}")
        field = pairs.parse_key(entry["field"], columns)[0]
        if field == "unique_id" or any(field == other for other, _ in comparisons):
            raise ValueError(f"comparison field {field!r} is the record key or is repeated")
        comparisons.append((field, _levels(field, entry["levels"])))

    thresholds = []
    for entry in pairs.check_entries(_section(config, "thresholds", list), "thresholds"):
        _check_keys(entry, f"threshold {entry['id']!r}", {"id", "description", "match_probability"})
        probability = _number(entry, f"threshold {entry['id']!r}", "match_probability",
                              "between 0 and 1", lambda v: 0 <= v <= 1)
        thresholds.append((entry["id"], float(probability)))

    em_rules = _rules(_section(em, "blocking_rules", list), "em.blocking_rules", columns)
    if len(em_rules) < 2:
        raise ValueError("em.blocking_rules needs at least two rules so every field can be trained")
    for field, _ in comparisons:
        if all(any(f == field for f, _ in keys) for _, keys in em_rules):
            raise ValueError(
                f"every EM blocking rule blocks on {field!r}, so its m-probabilities "
                "would never be estimated; leave it out of at least one rule"
            )

    return ModelConfig(
        comparisons=comparisons,
        prior_rules=_rules(_section(prior, "deterministic_rules", list), "prior.deterministic_rules", columns),
        recall=float(_number(prior, "prior", "recall", "above 0 and at most 1", lambda v: 0 < v <= 1)),
        max_pairs=_number(sampling, "u_estimation", "max_pairs", "a positive number", lambda v: v > 0),
        seed=int(_number(sampling, "u_estimation", "seed", "a whole number",
                         lambda v: isinstance(v, int))),
        convergence=float(_number(em, "em", "convergence", "a positive number", lambda v: v > 0)),
        max_iterations=int(_number(em, "em", "max_iterations", "a whole number of at least 1",
                                   lambda v: isinstance(v, int) and v >= 1)),
        em_rules=em_rules,
        thresholds=thresholds,
    )


# --- Splink objects ----------------------------------------------------------


def comparison_creator(field: str, levels: list[tuple[str, dict[str, Any]]]) -> CustomComparison:
    """One Splink comparison for `field` from its configured levels, in order."""
    built = []
    for kind, params in levels:
        level_class = LEVEL_TYPES[kind][0]
        built.append(level_class(**params) if kind == "else_level" else level_class(field, **params))
    return CustomComparison(comparison_levels=built, output_column_name=field)


def block_rule(keys: list[Key]):
    """A Splink blocking rule that needs every key to agree; `prefix` compares leading characters."""
    return block_on(
        *[field if prefix is None else ColumnExpression(field).substr(1, prefix) for field, prefix in keys]
    )


def load_input(con: duckdb.DuckDBPyConnection, fields: set[str]) -> pd.DataFrame:
    """`unique_id` plus the named columns, with an empty string read as missing."""
    columns = ", ".join(f"{pairs.key_sql('s', field, None)} AS {field}" for field in sorted(fields))
    return con.execute(
        f"SELECT s.unique_id, {columns} FROM {SOURCE_TABLE} s ORDER BY s.unique_id"
    ).df()


def new_linker(frame: pd.DataFrame, settings: SettingsCreator | Path | str) -> Linker:
    """A linker over its own in-memory DuckDB, so Splink's scratch tables stay out of the project DB.

    One thread, because DuckDB adds floats in a thread-dependent order: EM then ends
    in a different last bit from run to run, and architecture rule 4 asks for identical output.
    """
    connection = duckdb.connect(":memory:")
    connection.execute("SET threads = 1")
    return Linker(frame, settings, DuckDBAPI(connection), set_up_basic_logging=False)


def train(frame: pd.DataFrame, config: ModelConfig, candidate_rules: list[list[Key]]) -> Linker:
    """Train without labels: prior, then u by random sampling, then m by EM per blocking rule."""
    linker = new_linker(
        frame,
        SettingsCreator(
            link_type="dedupe_only",
            comparisons=[comparison_creator(field, levels) for field, levels in config.comparisons],
            blocking_rules_to_generate_predictions=[block_rule(keys) for keys in candidate_rules],
            em_convergence=config.convergence,
            max_iterations=config.max_iterations,
            retain_intermediate_calculation_columns=True,  # the waterfall chart needs them
            linker_uid=LINKER_UID,  # Splink otherwise draws a random one and stamps it into the JSON
        ),
    )
    training = linker.training
    training.estimate_probability_two_random_records_match(
        [block_rule(keys) for _, keys in config.prior_rules], recall=config.recall
    )
    training.estimate_u_using_random_sampling(max_pairs=config.max_pairs, seed=config.seed)
    for _, keys in config.em_rules:
        training.estimate_parameters_using_expectation_maximisation(block_rule(keys))
    return linker


def untrained_levels(settings: dict) -> list[str]:
    """`comparison: level` for each non-null level whose m or u probability was never estimated.

    Splink only warns when training never observes a level (for example an
    EM blocking rule that leaves it with no pairs) and then scores with a default
    value, so the model quietly rests on a number nobody estimated. Reading the
    saved settings makes that visible in the metrics.
    """
    return [
        f"{comparison['output_column_name']}: {level['label_for_charts']}"
        for comparison in settings["comparisons"]
        for level in comparison["comparison_levels"]
        if not level.get("is_null_level") and not {"m_probability", "u_probability"} <= level.keys()
    ]


def save_charts(linker: Linker, predictions, tf_fields: list[str], out_dir: Path) -> list[str]:
    """Write the diagnostic charts as HTML and return their file names."""
    visuals = linker.visualisations
    charts = {
        "match_weights": visuals.match_weights_chart(),
        "m_u_parameters": visuals.m_u_parameters_chart(),
        "parameter_estimates": visuals.parameter_estimate_comparisons_chart(),
        "match_weights_histogram": visuals.match_weights_histogram(predictions),
        **{f"tf_{field}": visuals.tf_adjustment_chart(field) for field in tf_fields},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, chart in charts.items():
        chart.save(str(out_dir / f"{name}.html"))
    return sorted(f"{name}.html" for name in charts)


# --- the stage ---------------------------------------------------------------


def _check_pair_set(con: duckdb.DuckDBPyConnection, table: str) -> None:
    """The scored pairs must be exactly Phase 3's approved candidate pairs, canonical and unique."""
    if not table_columns(con, blocking.UNION_TABLE):
        raise ValueError(f"{blocking.UNION_TABLE} does not exist; run the blocking stage first")
    differing = con.execute(
        f"SELECT (SELECT count(*) FROM (SELECT unique_id_l, unique_id_r FROM {table} "
        f"EXCEPT SELECT unique_id_l, unique_id_r FROM {blocking.UNION_TABLE})) + "
        f"(SELECT count(*) FROM (SELECT unique_id_l, unique_id_r FROM {blocking.UNION_TABLE} "
        f"EXCEPT SELECT unique_id_l, unique_id_r FROM {table})), "
        f"(SELECT count(*) FROM {table}) - "
        f"(SELECT count(*) FROM (SELECT DISTINCT unique_id_l, unique_id_r FROM {table} "
        f"WHERE unique_id_l < unique_id_r))"
    ).fetchone()
    if any(differing):
        raise ValueError(
            f"{table} does not match {blocking.UNION_TABLE}: {differing[0]} pairs differ and "
            f"{differing[1]} are non-canonical or duplicated"
        )


def run(
    db_path: Path | str = DEFAULT_DB_PATH,
    config_path: Path | str = CONFIG_PATH,
    model_json: Path | str | None = None,
    charts_dir: Path | str | None = None,
    blocking_config_path: Path | str = blocking.CONFIG_PATH,
) -> dict:
    """Train, score the approved candidate pairs, save everything, and return this stage's metrics.

    The output paths are looked up at call time, so a test that redirects
    `MODEL_JSON_PATH` or `CHARTS_DIR` redirects this stage too.
    """
    model_json = Path(model_json) if model_json is not None else MODEL_JSON_PATH
    charts_dir = Path(charts_dir) if charts_dir is not None else CHARTS_DIR
    with duckdb.connect(str(db_path)) as con:
        columns = table_columns(con, SOURCE_TABLE)
        if not columns:
            raise ValueError(f"table {SOURCE_TABLE!r} does not exist in {db_path}")
        config = load_config(config_path, columns)
        candidate_rules = [keys for _, keys in blocking.load_rules(blocking_config_path, columns)]
        needed = config.fields | {f for keys in candidate_rules for f, _ in keys}
        pairs.assert_inputs_usable(con, needed, SOURCE_TABLE)
        frame = load_input(con, needed)

    # Training and scoring finish in memory before anything of the previous run is replaced.
    linker = train(frame, config, candidate_rules)
    scored = linker.inference.predict()
    predictions = scored.as_pandas_dataframe()

    with duckdb.connect(str(db_path)) as con:
        remove_metrics(METRIC_PREFIX)
        pairs.drop_tables_with_prefix(con, TABLE_PREFIX)
        con.register("predictions_frame", predictions)
        con.execute(
            f"CREATE TABLE {PREDICTIONS_TABLE} AS SELECT * FROM predictions_frame "
            "ORDER BY unique_id_l, unique_id_r"
        )
        _check_pair_set(con, PREDICTIONS_TABLE)
        by_threshold = {
            threshold_id: pairs.write_pairs(
                con,
                f"{PAIRS_PREFIX}{threshold_id}",
                f"SELECT unique_id_l, unique_id_r FROM {PREDICTIONS_TABLE} "
                f"WHERE match_probability >= {probability!r} ORDER BY unique_id_l, unique_id_r",
            )
            for threshold_id, probability in config.thresholds
        }

    model_json.parent.mkdir(parents=True, exist_ok=True)
    settings = linker.misc.save_model_to_json(str(model_json), overwrite=True)
    charts = save_charts(linker, scored, config.tf_fields, charts_dir)

    metrics = {
        "model.record_count": len(frame),
        "model.comparison_count": len(config.comparisons),
        # Echoes of owner settings the report quotes, so reports read numbers from one place.
        "model.assumed_prior_recall": config.recall,
        "model.u_sampling_max_pairs": config.max_pairs,
        "model.u_sampling_seed": config.seed,
        "model.term_frequency_fields": config.tf_fields,
        "model.em_blocking_rule_ids": [rule_id for rule_id, _ in config.em_rules],
        "model.scored_pairs": len(predictions),
        "model.prior_probability_two_random_records_match": settings["probability_two_random_records_match"],
        "model.predicted_pairs_by_threshold": by_threshold,
        "model.untrained_levels": untrained_levels(settings),
        "model.charts": charts,
        **check_saved_model(db_path, model_json),
    }
    write_metrics(metrics)
    return metrics


# --- reproducibility and error-analysis helpers ------------------------------


def _scored_with_saved_model(db_path: Path | str, model_json: Path | str) -> tuple[Linker, pd.DataFrame]:
    """Reload the saved model (no training) and score the candidate pairs it was saved with."""
    with duckdb.connect(str(db_path), read_only=True) as con:
        fields = table_columns(con, SOURCE_TABLE) - {"unique_id"}
        frame = load_input(con, fields)
    linker = new_linker(frame, model_json)
    return linker, linker.inference.predict().as_pandas_dataframe()


def check_saved_model(db_path: Path | str = DEFAULT_DB_PATH, model_json: Path | str | None = None) -> dict:
    """Do the saved JSON and the stored `model_predictions` give the same scores?

    A saved model that cannot reproduce its own predictions is not a reproducible
    model. Returns whether the pair sets are identical and the largest difference in
    match probability between the two.
    """
    _, reloaded = _scored_with_saved_model(db_path, model_json if model_json is not None else MODEL_JSON_PATH)
    with duckdb.connect(str(db_path), read_only=True) as con:
        stored = con.execute(
            f"SELECT unique_id_l, unique_id_r, match_probability FROM {PREDICTIONS_TABLE}"
        ).df()
    both = stored.merge(
        reloaded[["unique_id_l", "unique_id_r", "match_probability"]],
        on=["unique_id_l", "unique_id_r"], how="outer", suffixes=("_stored", "_reloaded"), indicator=True,
    )
    same_pairs = bool((both["_merge"] == "both").all())
    difference = (both["match_probability_stored"] - both["match_probability_reloaded"]).abs().max()
    return {
        "model.saved_model_same_pairs": same_pairs,
        "model.saved_model_max_probability_difference": None if pd.isna(difference) else float(difference),
    }


def waterfall(
    db_path: Path | str,
    record_pairs: list[tuple[int, int]],
    out_path: Path | str,
    model_json: Path | str | None = None,
) -> None:
    """Save a waterfall chart for the pairs you name, by `(unique_id_l, unique_id_r)`.

    Choosing which pairs to look at (a false positive, a false negative) needs ground
    truth, so that selection belongs in `evaluate.py`; this only draws what it is given.
    """
    linker, scored = _scored_with_saved_model(db_path, model_json if model_json is not None else MODEL_JSON_PATH)
    wanted ={(min(a, b), max(a, b)) for a, b in record_pairs}
    keep = [pair in wanted for pair in zip(scored["unique_id_l"], scored["unique_id_r"])]
    records = scored[keep].to_dict(orient="records")
    missing = wanted - {(r["unique_id_l"], r["unique_id_r"]) for r in records}
    if missing:
        raise ValueError(f"pairs not among the scored candidate pairs: {sorted(missing)}")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    linker.visualisations.waterfall_chart(records).save(str(out_path))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="path to the DuckDB file")
    parser.add_argument("--config", default=str(CONFIG_PATH), help="path to model.yaml")
    args = parser.parse_args()

    for key, value in run(args.db, args.config).items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
