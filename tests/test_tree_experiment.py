"""Isolation and full-population recall checks for the authorised experiment."""
import pandas as pd
import numpy as np
from experiments.tree_comparison.run import split_entities, score
from experiments.tree_comparison.robustness import evidence_groups, subgroup_masks, true_pairs


def test_all_records_of_an_entity_stay_in_one_partition():
    truth = pd.DataFrame({'unique_id': range(60), 'true_cluster_id': [i // 3 for i in range(60)]})
    a = split_entities(truth, 42, [0.6, 0.2, 0.2])
    b = split_entities(truth, 42, [0.6, 0.2, 0.2])
    assert sum(len(t) for t in a.values()) == len(truth)
    seen = set()
    for name, rows in a.items():
        assert rows.equals(b[name])
        entities = set(rows.true_cluster_id)
        assert not seen & entities
        assert (rows.groupby('true_cluster_id').size() == 3).all()
        seen |= entities


def test_recall_counts_true_pairs_lost_to_blocking():
    result = score(np.array([1, 0]), np.array([0.9, 0.8]), 0.5, total_true=3)
    assert result['true_positives'] == 1
    assert result['false_positives'] == 1
    assert result['false_negatives'] == 2
    assert result['recall'] == 1 / 3


def test_evidence_groups_use_missing_before_equality():
    clean = pd.DataFrame({'unique_id': [1, 2, 3], 'soc_sec_id_std': [None, None, 'x'],
                          'date_of_birth_std': ['2000-01-01', '2000-01-01', None]})
    p = pd.DataFrame({'unique_id_l': [1, 1, 2], 'unique_id_r': [2, 3, 3]})
    groups = evidence_groups(p, clean)
    assert groups.identifier.tolist() == ['missing', 'missing', 'missing']
    assert groups.dob.tolist() == ['agree', 'missing', 'missing']
    joint = [mask for name, mask in subgroup_masks(groups).items() if '|' in name]
    assert np.stack(joint).sum(axis=0).tolist() == [1, 1, 1]


def test_subgroup_denominator_includes_true_pairs_excluded_from_candidates():
    truth = pd.DataFrame({'unique_id': [1, 2, 3, 4], 'true_cluster_id': ['a', 'a', 'a', 'b']})
    p = true_pairs(truth)
    assert p.values.tolist() == [[1, 2], [1, 3], [2, 3]]
    clean = pd.DataFrame({'unique_id': [1, 2, 3, 4], 'soc_sec_id_std': ['x', 'x', 'y', 'z'],
                          'date_of_birth_std': ['2000-01-01'] * 4})
    masks = subgroup_masks(evidence_groups(p, clean))
    assert masks['identifier:disagree'].sum() == 2
    result = score(np.array([1]), np.array([0.9]), 0.5, int(masks['identifier:disagree'].sum()))
    assert result['false_negatives'] == 1
    assert result['recall'] == 0.5
