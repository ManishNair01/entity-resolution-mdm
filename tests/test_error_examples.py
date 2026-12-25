"""Evaluation-only selection must separate classification and blocking failures."""
import pandas as pd
from experiments.tree_comparison.error_examples import select_examples


def test_examples_distinguish_in_sample_false_positive_and_two_kinds_of_miss():
    train_p = pd.DataFrame({'unique_id_l': [10], 'unique_id_r': [11], 'match_probability': [0.7]})
    train_truth = pd.DataFrame({'unique_id': [10, 11], 'true_cluster_id': ['a', 'b']})
    test_p = pd.DataFrame({'unique_id_l': [1, 1, 2], 'unique_id_r': [2, 3, 3], 'match_probability': [0.2, 0.9, 0.8]})
    test_truth = pd.DataFrame({'unique_id': [1, 2, 3], 'true_cluster_id': ['c', 'c', 'c']})
    candidates = test_p.loc[[0, 2], ['unique_id_l', 'unique_id_r']]
    clean = pd.DataFrame({'unique_id': [1, 2, 3], 'soc_sec_id_std': ['x', 'y', 'z'],
        'date_of_birth_std': ['2000-01-01', '2000-02-01', '2000-03-01']})
    examples, counts = select_examples(train_p, train_truth, test_p, test_truth, candidates, clean, 0.5)
    assert counts['training_false_positives'] == 1
    assert counts['test_scored_false_negatives'] == 1
    assert counts['test_blocked_false_negatives'] == 1
    assert examples['test_scored_false_negative']['unique_id_r'] == 2
    # Blocked pairs remain misses even if their retrospective score is above cutoff.
    assert examples['test_blocked_false_negative']['match_probability'] == 0.9
    assert not any('true_cluster_id' in row for row in examples.values())
