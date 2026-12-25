"""Phase 4: the wiring around Splink, not the modeling choices.

The comparisons, levels, prior, sampling and EM settings in `config/model.yaml` are
the owner's. These tests feed the engine a small throwaway configuration over a
hand-built table of invented people, to check what it does with *whatever* choices
it is given: refuse an incomplete configuration, pass only the named columns to
Splink, score exactly Phase 3's candidate pairs, write contract-shaped pair tables,
save a model that reproduces its own predictions, and repeat itself run to run. The
toy values are test fixtures; nothing here says what the real model should use.
Scoring against ground truth is `evaluate.py`'s job and is not tested here.
"""

from __future__ import annotations

import copy
import json
import random

import duckdb
import pytest
import yaml

from src import blocking, ingest, model, pairs

FIELDS = ["given_name_std", "surname_std", "date_of_birth_std", "postcode_std", "soc_sec_id_std", "suburb_std"]
COLUMNS = set(FIELDS) | {"unique_id"}  # what matching_customers offers (plus the unused extra column)
GIVEN = ["mary", "mark", "ann", "john", "jane", "peter", "paul", "lucy", "emma", "noah", "olivia", "liam"]
SURNAMES = ["smith", "jones", "brown", "taylor", "wilson", "evans", "thomas", "roberts", "walker", "wright",
            "robinson", "thompson", "white", "hughes", "edwards", "green", "hall", "wood", "harris", "lewis"]
SUBURBS = ["hobart", "perth", "darwin", "cairns", "geelong", "newcastle", "albury", "bendigo"]

BLOCKING_CONFIG = {
    "rules": [
        {"id": "surname", "description": "d", "keys": ["surname_std"]},
        {"id": "date_of_birth", "description": "d", "keys": ["date_of_birth_std"]},
        {"id": "postcode_given_initial", "description": "d",
         "keys": ["postcode_std", {"field": "given_name_std", "prefix": 1}]},
        {"id": "soc_sec_id", "description": "d", "keys": ["soc_sec_id_std"]},
    ]
}
# Throwaway fixture values, chosen only so Splink can train on ~300 invented records.
MODEL_CONFIG = {
    "comparisons": [
        {"field": "surname_std", "levels": [
            {"type": "null_level"},
            {"type": "exact_match", "term_frequency_adjustments": True},
            {"type": "jaro_winkler", "distance_threshold": 0.88},
            {"type": "else_level"}]},
        {"field": "given_name_std", "levels": [
            {"type": "null_level"}, {"type": "exact_match"},
            {"type": "jaro_winkler", "distance_threshold": 0.9}, {"type": "else_level"}]},
        {"field": "date_of_birth_std", "levels": [
            {"type": "null_level"}, {"type": "exact_match"}, {"type": "else_level"}]},
        {"field": "postcode_std", "levels": [
            {"type": "null_level"}, {"type": "exact_match"}, {"type": "else_level"}]},
        {"field": "suburb_std", "levels": [
            {"type": "null_level"}, {"type": "exact_match"}, {"type": "else_level"}]},
    ],
    "prior": {
        "deterministic_rules": [{"id": "ssid", "description": "d", "keys": ["soc_sec_id_std"]}],
        "recall": 0.8,
    },
    "u_estimation": {"max_pairs": 100000, "seed": 1},
    "em": {
        "convergence": 0.0001,
        "max_iterations": 10,
        "blocking_rules": [
            {"id": "by_dob", "description": "d", "keys": ["date_of_birth_std"]},
            {"id": "by_surname", "description": "d", "keys": ["surname_std"]},
        ],
    },
    "thresholds": [
        {"id": "p50", "description": "d", "match_probability": 0.5},
        {"id": "p90", "description": "d", "match_probability": 0.9},
    ],
}


def invented_people():
    """About 300 deterministic rows: 120 invented people, each seen one to three times, some noisily."""
    rng = random.Random(11)
    rows, next_id = [], 0
    for _ in range(120):
        person = {
            "given_name_std": rng.choice(GIVEN),
            "surname_std": rng.choice(SURNAMES),
            "date_of_birth_std": f"{rng.randint(1940, 2004)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
            "postcode_std": str(rng.randint(2000, 2060)),
            "soc_sec_id_std": str(rng.randint(1000000, 9999999)),
            "suburb_std": rng.choice(SUBURBS),
        }
        for copy_number in range(rng.randint(1, 3)):
            row = dict(person)
            if copy_number:
                if rng.random() < 0.3:
                    row["surname_std"] = row["surname_std"][:-1]
                if rng.random() < 0.2:
                    row["postcode_std"] = str(rng.randint(2000, 2060))
                if rng.random() < 0.15:
                    row[rng.choice(FIELDS)] = None
            rows.append((next_id, *[row[f] for f in FIELDS]))
            next_id += 1
    return rows


def write_yaml(path, data):
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def make_db(path):
    with duckdb.connect(str(path)) as con:
        con.execute(
            "CREATE TABLE matching_customers (unique_id BIGINT, given_name_std VARCHAR, surname_std VARCHAR, "
            "date_of_birth_std VARCHAR, postcode_std VARCHAR, soc_sec_id_std VARCHAR, suburb_std VARCHAR, "
            "never_passed_to_splink VARCHAR)"
        )
        con.executemany(
            "INSERT INTO matching_customers VALUES (?, ?, ?, ?, ?, ?, ?, 'x')", invented_people()
        )
        con.execute(
            "CREATE TABLE dq_violations_std (unique_id BIGINT, rule_id VARCHAR, field VARCHAR, "
            "dimension VARCHAR, severity VARCHAR, value VARCHAR)"
        )
    return path


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    """A toy database with Phase 3's blocking already run, plus its config files and output paths."""
    monkeypatch.setattr(ingest, "METRICS_PATH", tmp_path / "metrics.json")
    db = make_db(tmp_path / "toy.duckdb")
    blocking_config = write_yaml(tmp_path / "blocking.yaml", BLOCKING_CONFIG)
    blocking.run(db, blocking_config, source_table="matching_customers")
    return {
        "db": db,
        "config": write_yaml(tmp_path / "model.yaml", MODEL_CONFIG),
        "blocking_config": blocking_config,
        "model_json": tmp_path / "model.json",
        "charts_dir": tmp_path / "charts",
        "tmp": tmp_path,
    }


def run_stage(ws, config=None):
    return model.run(
        ws["db"],
        config or ws["config"],
        model_json=ws["model_json"],
        charts_dir=ws["charts_dir"],
        blocking_config_path=ws["blocking_config"],
    )


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """One trained run shared by the read-only tests (training takes a few seconds)."""
    tmp = tmp_path_factory.mktemp("model")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(ingest, "METRICS_PATH", tmp / "metrics.json")
    try:
        db = make_db(tmp / "toy.duckdb")
        blocking_config = write_yaml(tmp / "blocking.yaml", BLOCKING_CONFIG)
        blocking.run(db, blocking_config, source_table="matching_customers")
        ws = {
            "db": db, "config": write_yaml(tmp / "model.yaml", MODEL_CONFIG),
            "blocking_config": blocking_config, "model_json": tmp / "model.json",
            "charts_dir": tmp / "charts", "tmp": tmp,
        }
        ws["metrics"] = run_stage(ws)
        yield ws
    finally:
        monkeypatch.undo()


def rows(db, sql):
    with duckdb.connect(str(db), read_only=True) as con:
        return con.execute(sql).fetchall()


def tables(db):
    return {name for (name,) in rows(db, "SHOW TABLES")}


# --- configuration: nothing is assumed, everything is checked ------------------


def test_load_config_accepts_a_complete_configuration(tmp_path):
    config = model.load_config(write_yaml(tmp_path / "m.yaml", MODEL_CONFIG), COLUMNS)
    assert [field for field, _ in config.comparisons][:2] == ["surname_std", "given_name_std"]
    assert config.tf_fields == ["surname_std"]
    assert config.thresholds == [("p50", 0.5), ("p90", 0.9)]
    assert config.fields == {"surname_std", "given_name_std", "date_of_birth_std", "postcode_std",
                             "suburb_std", "soc_sec_id_std"}


@pytest.mark.parametrize("section", ["comparisons", "prior", "u_estimation", "em", "thresholds"])
def test_an_empty_section_is_refused_and_names_the_open_decision(tmp_path, section):
    config = copy.deepcopy(MODEL_CONFIG)
    config[section] = [] if isinstance(config[section], list) else {}
    with pytest.raises(ValueError, match=rf"'{section}' is empty.*OPEN-DECISIONS"):
        model.load_config(write_yaml(tmp_path / "m.yaml", config), COLUMNS)


def test_the_unfilled_skeleton_shape_is_refused(tmp_path):
    skeleton = {"comparisons": [], "prior": {}, "u_estimation": {}, "em": {}, "thresholds": []}
    with pytest.raises(ValueError, match="owner decision"):
        model.load_config(write_yaml(tmp_path / "m.yaml", skeleton), COLUMNS)


def test_a_missing_file_is_an_error_not_an_empty_model(tmp_path):
    with pytest.raises(FileNotFoundError):
        model.load_config(tmp_path / "absent.yaml")


def mutate(tmp_path, change):
    config = copy.deepcopy(MODEL_CONFIG)
    change(config)
    return write_yaml(tmp_path / "m.yaml", config)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda c: c["comparisons"][0]["levels"].__setitem__(0, {"type": None}), "write null_level"),
        (lambda c: c["comparisons"][0]["levels"].__setitem__(0, {"type": "soundex"}), "not one of"),
        (lambda c: c["comparisons"][0]["levels"].__setitem__(2, {"type": "jaro_winkler"}), "missing"),
        (lambda c: c["comparisons"][0]["levels"].__setitem__(
            2, {"type": "jaro_winkler", "distance_threshold": 0.9, "cutoff": 1}), "unknown"),
        (lambda c: c["comparisons"][0]["levels"].__setitem__(
            2, {"type": "jaro_winkler", "distance_threshold": "0.9"}), "must be a number"),
        (lambda c: c["comparisons"][0]["levels"].__setitem__(
            1, {"type": "exact_match", "term_frequency_adjustments": 1}), "true or false"),
        (lambda c: c["comparisons"][0].__setitem__("levels", []), "non-empty list of levels"),
        (lambda c: c["comparisons"][1].__setitem__("field", "surname_std"), "repeated"),
        (lambda c: c["comparisons"][1].__setitem__("field", "unique_id"), "record key"),
        (lambda c: c["comparisons"][1].__setitem__("field", "not_a_column"), "not a column"),
        (lambda c: c["comparisons"][1].__setitem__("field", {"field": "surname_std", "prefix": 2}), "column name"),
        (lambda c: c["prior"].__setitem__("recall", 0), "above 0"),
        (lambda c: c["prior"].__setitem__("recall", 1.5), "above 0"),
        (lambda c: c["prior"].__setitem__("recall", True), "above 0"),
        (lambda c: c["prior"].__setitem__("extra", 1), "unknown setting"),
        (lambda c: c["u_estimation"].__setitem__("max_pairs", "1e7"), "positive number"),
        (lambda c: c["u_estimation"].__setitem__("seed", 1.5), "whole number"),
        (lambda c: c["em"].__setitem__("convergence", 0), "positive number"),
        (lambda c: c["em"].__setitem__("max_iterations", 0), "at least 1"),
        (lambda c: c["thresholds"][0].__setitem__("match_probability", 1.2), "between 0 and 1"),
        (lambda c: c["thresholds"].append(dict(c["thresholds"][0])), "duplicate id"),
    ],
)
def test_invalid_settings_are_refused_with_a_reason(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        model.load_config(mutate(tmp_path, change), COLUMNS)


def test_em_needs_two_rules_and_every_field_left_out_of_at_least_one(tmp_path):
    with pytest.raises(ValueError, match="at least two"):
        model.load_config(mutate(tmp_path, lambda c: c["em"]["blocking_rules"].pop()), COLUMNS)

    def both_block_on_postcode(config):
        for rule in config["em"]["blocking_rules"]:
            rule["keys"].append({"field": "postcode_std", "prefix": 2})

    with pytest.raises(ValueError, match="'postcode_std'.*never be estimated"):
        model.load_config(mutate(tmp_path, both_block_on_postcode), COLUMNS)


# --- Splink objects --------------------------------------------------------------


def test_block_rule_pairs_agree_with_phase_3_pair_counts():
    """Cross-check: Splink's count for a translated rule equals the Phase 3 pair engine's."""
    from splink import DuckDBAPI
    from splink.blocking_analysis import count_comparisons_from_blocking_rule

    rows_ = invented_people()
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE t (unique_id BIGINT, given_name_std VARCHAR, surname_std VARCHAR, "
            "date_of_birth_std VARCHAR, postcode_std VARCHAR, soc_sec_id_std VARCHAR, suburb_std VARCHAR)"
        )
        con.executemany("INSERT INTO t VALUES (?, ?, ?, ?, ?, ?, ?)", rows_)
        frame = con.execute("SELECT * FROM t").fetch_df()
        for rule in BLOCKING_CONFIG["rules"]:
            keys = pairs.parse_keys(rule["keys"])
            mine = len(con.execute(pairs.pairs_select("t", keys)).fetchall())
            theirs = count_comparisons_from_blocking_rule(
                table_or_tables=frame, blocking_rule=model.block_rule(keys),
                link_type="dedupe_only", db_api=DuckDBAPI(),
            )["number_of_comparisons_to_be_scored_post_filter_conditions"]
            assert mine == theirs, rule["id"]


def test_splink_runs_on_one_thread_so_floats_repeat_exactly():
    """On the real 5,000 records, a multi-threaded EM ended in a different last bit each run.

    A small table can't show that, so this checks the setting itself. `_con` is Splink's
    own attribute for its DuckDB connection.
    """
    import pandas as pd
    from splink import SettingsCreator

    levels = [("null_level", {}), ("exact_match", {}), ("else_level", {})]
    settings = SettingsCreator(link_type="dedupe_only", comparisons=[model.comparison_creator("a", levels)])
    linker = model.new_linker(pd.DataFrame({"unique_id": [1, 2], "a": ["x", "x"]}), settings)
    assert linker._db_api._con.execute("SELECT current_setting('threads')").fetchone() == (1,)


def test_the_input_holds_only_the_named_columns_and_reads_blank_as_missing(tmp_path):
    db = make_db(tmp_path / "toy.duckdb")
    with duckdb.connect(str(db)) as con:
        con.execute("UPDATE matching_customers SET surname_std = '' WHERE unique_id = 0")
        frame = model.load_input(con, {"surname_std", "postcode_std"})
    assert list(frame.columns) == ["unique_id", "postcode_std", "surname_std"]
    assert frame.loc[frame.unique_id == 0, "surname_std"].isna().all()


# --- the stage ----------------------------------------------------------------------


def test_stage_scores_exactly_the_phase_3_candidate_pairs(trained):
    scored = rows(trained["db"], f"SELECT unique_id_l, unique_id_r FROM {model.PREDICTIONS_TABLE}")
    union = rows(trained["db"], f"SELECT unique_id_l, unique_id_r FROM {blocking.UNION_TABLE}")
    assert sorted(scored) == sorted(union)
    assert all(left < right for left, right in scored)
    assert trained["metrics"]["model.scored_pairs"] == len(union)


def test_predictions_carry_scores_and_no_columns_beyond_the_named_ones(trained):
    columns = {name for (name, *_) in rows(trained["db"], f"DESCRIBE {model.PREDICTIONS_TABLE}")}
    assert {"match_weight", "match_probability", "unique_id_l", "unique_id_r"} <= columns
    assert not any("never_passed_to_splink" in name for name in columns)
    named = {"unique_id", "match_weight", "match_probability", "match_key", *FIELDS}
    stems = {name.removesuffix("_l").removesuffix("_r").removeprefix("gamma_").removeprefix("bf_tf_adj_")
             .removeprefix("bf_").removeprefix("tf_") for name in columns}
    assert stems <= named, f"unexpected columns: {sorted(stems - named)}"
    probabilities = [p for (p,) in rows(trained["db"], f"SELECT match_probability FROM {model.PREDICTIONS_TABLE}")]
    assert probabilities and all(0 <= p <= 1 for p in probabilities)


def test_threshold_tables_follow_the_pair_contract_and_nest(trained):
    db = trained["db"]
    for threshold_id, probability in (("p50", 0.5), ("p90", 0.9)):
        table = f"{model.PAIRS_PREFIX}{threshold_id}"
        assert [name for (name, *_) in rows(db, f"DESCRIBE {table}")] == list(pairs.PAIR_COLUMNS)
        found = rows(db, f"SELECT unique_id_l, unique_id_r FROM {table}")
        assert found == sorted(set(found)) and all(left < right for left, right in found)
        expected = rows(
            db,
            f"SELECT count(*) FROM {model.PREDICTIONS_TABLE} WHERE match_probability >= {probability}",
        )[0][0]
        assert len(found) == expected == trained["metrics"]["model.predicted_pairs_by_threshold"][threshold_id]
    strict = set(rows(db, f"SELECT * FROM {model.PAIRS_PREFIX}p90"))
    loose = set(rows(db, f"SELECT * FROM {model.PAIRS_PREFIX}p50"))
    assert strict <= loose


def test_stage_reports_label_free_metrics_and_writes_charts(trained):
    metrics = trained["metrics"]
    assert metrics["model.record_count"] == len(invented_people())
    assert metrics["model.comparison_count"] == 5
    assert 0 < metrics["model.prior_probability_two_random_records_match"] < 1
    written = json.loads(ingest.METRICS_PATH.read_text(encoding="utf-8"))
    assert written["model.scored_pairs"] == metrics["model.scored_pairs"]
    for name in ("match_weights", "m_u_parameters", "parameter_estimates",
                 "match_weights_histogram", "tf_surname_std"):
        assert (trained["charts_dir"] / f"{name}.html").stat().st_size > 0, name
    assert sorted(metrics["model.charts"]) == sorted(p.name for p in trained["charts_dir"].glob("*.html"))


def test_untrained_levels_are_listed_from_the_saved_settings():
    settings = {"comparisons": [{"output_column_name": "surname_std", "comparison_levels": [
        {"label_for_charts": "surname is NULL", "is_null_level": True},
        {"label_for_charts": "Exact", "m_probability": 0.7, "u_probability": 0.1},
        {"label_for_charts": "Fuzzy"},
        {"label_for_charts": "Else", "m_probability": 0.1},
    ]}]}
    assert model.untrained_levels(settings) == ["surname_std: Fuzzy", "surname_std: Else"]
    settings["comparisons"][0]["comparison_levels"][2:] = []
    assert model.untrained_levels(settings) == []


def test_the_stage_reports_untrained_levels(trained):
    """The toy data never contains a given-name pair at Jaro-Winkler 0.9 without being exact."""
    assert trained["metrics"]["model.untrained_levels"] == [
        "given_name_std: Jaro-Winkler distance of given_name_std >= 0.9"
    ]


def test_saved_model_reproduces_its_own_predictions(trained):
    assert trained["metrics"]["model.saved_model_same_pairs"] is True
    assert trained["metrics"]["model.saved_model_max_probability_difference"] < 1e-9
    saved = json.loads(trained["model_json"].read_text(encoding="utf-8"))
    assert [c["output_column_name"] for c in saved["comparisons"]][0] == "surname_std"


def test_stage_writes_only_model_tables_and_leaves_earlier_ones_alone(workspace):
    before = {t: rows(workspace["db"], f"SELECT count(*) FROM {t}")[0][0] for t in tables(workspace["db"])}
    run_stage(workspace)
    after = tables(workspace["db"])
    assert {t for t in after if t.startswith(model.TABLE_PREFIX)} == {
        model.PREDICTIONS_TABLE, f"{model.PAIRS_PREFIX}p50", f"{model.PAIRS_PREFIX}p90"}
    for table, count in before.items():
        assert rows(workspace["db"], f"SELECT count(*) FROM {table}")[0][0] == count, table


def test_two_runs_give_identical_output(workspace):
    """AGENTS.md architecture rule 4. Splink's term-frequency chart is the one exception:
    it picks among tied frequencies in an unstable order, so it is left out of the byte comparison.
    """
    stable = lambda: {p.name: p.read_bytes() for p in workspace["charts_dir"].glob("*.html")
                      if not p.name.startswith("tf_")}
    run_stage(workspace)
    first_json = workspace["model_json"].read_bytes()
    first_charts = stable()
    first = rows(workspace["db"], f"SELECT * FROM {model.PREDICTIONS_TABLE} ORDER BY unique_id_l, unique_id_r")

    run_stage(workspace)

    assert workspace["model_json"].read_bytes() == first_json
    assert rows(workspace["db"], f"SELECT * FROM {model.PREDICTIONS_TABLE} ORDER BY unique_id_l, unique_id_r") == first
    assert first_charts and stable() == first_charts


def test_a_removed_threshold_leaves_no_stale_table(workspace, tmp_path):
    run_stage(workspace)
    smaller = copy.deepcopy(MODEL_CONFIG)
    smaller["thresholds"] = smaller["thresholds"][:1]
    run_stage(workspace, write_yaml(tmp_path / "smaller.yaml", smaller))
    assert f"{model.PAIRS_PREFIX}p90" not in tables(workspace["db"])
    assert f"{model.PAIRS_PREFIX}p50" in tables(workspace["db"])


def test_an_incomplete_config_refuses_and_keeps_the_previous_output(workspace, tmp_path):
    run_stage(workspace)
    before = rows(workspace["db"], f"SELECT count(*) FROM {model.PREDICTIONS_TABLE}")[0][0]
    unfilled = {"comparisons": [], "prior": {}, "u_estimation": {}, "em": {}, "thresholds": []}
    with pytest.raises(ValueError, match="owner decision"):
        run_stage(workspace, write_yaml(tmp_path / "unfilled.yaml", unfilled))
    assert rows(workspace["db"], f"SELECT count(*) FROM {model.PREDICTIONS_TABLE}")[0][0] == before


def test_candidate_pairs_that_differ_from_phase_3_are_refused(workspace):
    run_stage(workspace)
    with duckdb.connect(str(workspace["db"])) as con:
        con.execute(f"DELETE FROM {blocking.UNION_TABLE} WHERE rowid = 0")
    with pytest.raises(ValueError, match="does not match blocking_pairs_union"):
        run_stage(workspace)


def test_a_flagged_invalid_value_still_present_is_refused(workspace):
    with duckdb.connect(str(workspace["db"])) as con:
        con.execute(
            "INSERT INTO dq_violations_std VALUES (0, 'DQ-V-002', 'postcode_std', 'validity', 'error', 'x')"
        )
    with pytest.raises(ValueError, match="flagged invalid"):
        run_stage(workspace)


def test_waterfall_charts_the_named_pairs_and_rejects_others(trained, tmp_path):
    left, right = rows(
        trained["db"],
        f"SELECT unique_id_l, unique_id_r FROM {model.PREDICTIONS_TABLE} ORDER BY match_probability DESC LIMIT 1",
    )[0]
    out = tmp_path / "waterfall.html"
    model.waterfall(trained["db"], [(right, left)], out, trained["model_json"])  # either order is accepted
    assert out.stat().st_size > 0
    with pytest.raises(ValueError, match="not among the scored candidate pairs"):
        model.waterfall(trained["db"], [(0, 10**6)], tmp_path / "none.html", trained["model_json"])
