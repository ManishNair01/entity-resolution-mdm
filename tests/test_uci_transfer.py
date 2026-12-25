"""Feature alignment and weighting checks for isolated UCI augmentation."""
import numpy as np
import pandas as pd
from experiments.uci_transfer.run import exact_feature, uci_features, balanced_weights, UCI_COLUMNS, febrl_pairs


def test_missing_values_do_not_become_agreements():
    assert exact_feature(pd.Series([None, 'a', 'a', '']),
                         pd.Series([None, 'a', 'b', ''])).tolist() == [-1, 1, 0, -1]


def test_uci_only_exact_equality_counts_as_agreement():
    frame = pd.DataFrame({c: [1.0, 0.99, 0.0, np.nan] for c in UCI_COLUMNS})
    x = uci_features(frame)
    assert (x.iloc[0] == 1).all()
    assert (x.iloc[1] == 0).all()
    assert (x.iloc[2] == 0).all()
    assert (x.iloc[3] == -1).all()


def test_each_class_has_equal_weight_despite_sampling():
    y = np.array([0, 0, 0, 1])
    w = balanced_weights(y, 8)
    assert np.isclose(w[y == 0].sum(), 4)
    assert np.isclose(w[y == 1].sum(), 4)


def test_pairs_and_date_features_align_without_ids_as_features():
    frame = pd.DataFrame({'unique_id': [1, 2, 3], 'surname_std': ['a', 'a', 'b'],
        'given_name_std': ['x', 'y', 'x'], 'postcode_std': ['1000', '1000', '2000'],
        'date_of_birth_std': ['2000-01-02', '2000-03-02', None]})
    p, x = febrl_pairs(frame, [('surname', [('surname_std', None)])])
    assert p.values.tolist() == [[1, 2]]
    assert x.values.tolist() == [[0, 1, 1, 0, 1, 1]]
    assert not any('id' in name for name in x.columns)
