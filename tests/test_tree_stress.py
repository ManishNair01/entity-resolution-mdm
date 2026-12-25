"""Perturbation reproducibility and preservation of identity/source evidence."""
import pandas as pd
from experiments.tree_comparison.stress import perturb


def test_edits_are_reproducible_and_do_not_mutate_input_or_ids():
    original = pd.DataFrame({'unique_id': [1, 2], 'given_name_std': ['anna', None],
        'surname_std': ['smith', 'a'], 'date_of_birth_std': ['2000-02-28', None],
        'soc_sec_id_std': ['1234567', '7654321'], 'postcode_std': ['2000', '3000']})
    snapshot = original.copy(deep=True)
    scenario = dict(missing_rate=0, name_typo_rate=1, dob_shift_rate=1, identifier_error_rate=1)
    a, changes = perturb(original, scenario, 42, [1])
    b, repeated = perturb(original, scenario, 42, [1])
    assert original.equals(snapshot)
    assert a.equals(b) and changes.equals(repeated)
    assert a.unique_id.equals(original.unique_id)
    assert a.loc[0, 'date_of_birth_std'] == '2000-02-29'
    assert pd.isna(a.loc[1, 'date_of_birth_std'])
    assert pd.isna(a.loc[1, 'given_name_std'])
    assert a.postcode_std.equals(original.postcode_std)
    assert a.loc[0, 'given_name_std'] != original.loc[0, 'given_name_std']
    assert all(sum(x != y for x, y in zip(left, right)) == 1
               for left, right in zip(a.soc_sec_id_std, original.soc_sec_id_std))


def test_missingness_takes_precedence_and_does_not_touch_ids():
    original = pd.DataFrame({'unique_id': [1], 'surname_std': ['a'], 'soc_sec_id_std': ['123']})
    scenario = dict(missing_rate=1, name_typo_rate=1, dob_shift_rate=1, identifier_error_rate=1)
    edited, changes = perturb(original, scenario, 42, [1])
    assert edited.unique_id.tolist() == [1]
    assert edited.surname_std.isna().all() and edited.soc_sec_id_std.isna().all()
    assert changes.operation.tolist() == ['missing', 'missing']
