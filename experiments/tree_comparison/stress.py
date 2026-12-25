"""Freeze trained models, perturb held-out records, isolate scoring/blocking losses."""
from pathlib import Path
import sys
import json
import hashlib
from dataclasses import replace
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import duckdb
import numpy as np
import pandas as pd
import yaml
from sklearn.tree import DecisionTreeClassifier
from src import model, blocking, pairs, ingest
from experiments.tree_comparison.run import split_entities, labels_for, positive_probability
from experiments.tree_comparison.robustness import true_pairs, evaluate

HERE = Path(__file__).resolve().parent
PAIR_KEYS = ['unique_id_l', 'unique_id_r']


def perturb(frame, scenario, seed, offsets):
    changed = frame.copy(deep=True)
    rng = np.random.default_rng(seed)
    operations = []
    for field in sorted(set(frame.columns) - {'unique_id'}):
        for index in frame.index:
            value = frame.at[index, field]
            if pd.isna(value) or value == '':
                continue
            missing_roll, edit_roll = rng.random(2)
            result, operation = value, None
            if missing_roll < scenario['missing_rate']:
                result, operation = None, 'missing'
            elif field in ('given_name_std', 'surname_std') and edit_roll < scenario['name_typo_rate']:
                chars = list(str(value))
                swaps = [i for i in range(len(chars) - 1) if chars[i] != chars[i+1]]
                if swaps:
                    pos = int(rng.choice(swaps))
                    chars[pos], chars[pos+1] = chars[pos+1], chars[pos]
                    operation = 'adjacent_character_swap'
                else:
                    pos = int(rng.integers(len(chars)))
                    chars[pos] = 'x' if chars[pos] != 'x' else 'y'
                    operation = 'character_substitution'
                result = ''.join(chars)
            elif field == 'date_of_birth_std' and edit_roll < scenario['dob_shift_rate']:
                result = (pd.Timestamp(value) + pd.Timedelta(days=int(rng.choice(offsets)))).strftime('%Y-%m-%d')
                operation = 'date_offset'
            elif field == 'soc_sec_id_std' and edit_roll < scenario['identifier_error_rate']:
                chars = list(str(value))
                pos = int(rng.integers(len(chars)))
                digits = [d for d in '0123456789' if d != chars[pos]]
                chars[pos] = str(rng.choice(digits))
                result, operation = ''.join(chars), 'digit_substitution'
            if operation:
                changed.at[index, field] = result
                operations.append(dict(unique_id=int(frame.at[index, 'unique_id']), field=field, operation=operation))
    assert changed.unique_id.equals(frame.unique_id)
    return changed, pd.DataFrame(operations, columns=['unique_id', 'field', 'operation'])


def candidates(frame, rules):
    with duckdb.connect() as con:
        con.register('records', frame)
        query = ' UNION '.join('(' + pairs.pairs_select('records', keys) + ')' for keys in rules)
        return con.execute(f'SELECT * FROM ({query}) ORDER BY unique_id_l, unique_id_r').df()


def score_union(frame, settings, requested):
    """Score held-out pairs exhaustively in memory, then select requested pairs."""
    scoring = dict(settings)
    scoring['blocking_rules_to_generate_predictions'] = ['1=1']
    linker = model.new_linker(frame, scoring)
    p = linker.inference.predict().as_pandas_dataframe()
    p = requested.merge(p, on=PAIR_KEYS, how='left', validate='one_to_one').sort_values(PAIR_KEYS).reset_index(drop=True)
    assert len(p) == len(requested)
    assert set(map(tuple, p[PAIR_KEYS].to_numpy())) == set(map(tuple, requested.to_numpy()))
    return p


def main():
    base = yaml.safe_load((HERE / 'settings.yaml').read_text())
    stress = yaml.safe_load((HERE / 'stress.yaml').read_text())
    config = replace(model.load_config(HERE / 'model.yaml'), recall=stress['prior_recall'])
    fields = [f for f, _ in config.comparisons]
    features = ['gamma_' + f for f in fields]
    rules = [keys for _, keys in blocking.load_rules()]
    with duckdb.connect(str(ROOT / 'data/mdm.duckdb'), read_only=True) as con:
        truth = con.execute('SELECT unique_id, true_cluster_id FROM raw_customers ORDER BY unique_id').df()
        clean = model.load_input(con, set(fields))
    split = split_entities(truth, stress['split_seed'], base['split'])
    train = clean.loc[clean.unique_id.isin(split['train'].unique_id)].copy()
    test = clean.loc[clean.unique_id.isin(split['test'].unique_id)].copy()
    linker = model.train(train, config, rules)
    fitted = linker.misc.save_model_to_json()
    fitted_hash = hashlib.sha256(json.dumps(fitted, sort_keys=True).encode()).hexdigest()
    train_p = linker.inference.predict().as_pandas_dataframe()
    targets = {'teacher_tree': (train_p.match_probability.to_numpy() >= base['teacher_threshold']).astype(int),
               'supervised_tree': labels_for(train_p, split['train'])}
    trees = {name: DecisionTreeClassifier(max_depth=base['max_depth'], min_samples_leaf=base['min_samples_leaf'],
        class_weight='balanced', random_state=base['seed']).fit(train_p[features], y) for name, y in targets.items()}
    tree_hashes = {name: hashlib.sha256(tree.tree_.threshold.tobytes() + tree.tree_.value.tobytes()).hexdigest()
                   for name, tree in trees.items()}
    original = candidates(test, rules)
    total_true = len(true_pairs(split['test']))
    original_true = int(labels_for(original, split['test']).sum())
    out = HERE / 'stress_outputs'
    out.mkdir(exist_ok=True)
    metrics = dict(base_settings=base, stress_settings=stress, total_test_true_pairs=total_true,
        original_candidate_true_pairs=original_true, untrained_levels=model.untrained_levels(fitted),
        model_sha256=fitted_hash, tree_sha256=tree_hashes, scenarios={})
    for scenario in stress['scenarios']:
        print('Stress scenario ' + scenario['id'], flush=True)
        corrupted, changes = perturb(test, scenario, stress['perturbation_seed'], stress['dob_offsets_days'])
        regenerated = candidates(corrupted, rules)
        union = pd.concat([original, regenerated]).drop_duplicates().sort_values(PAIR_KEYS).reset_index(drop=True)
        scored = score_union(corrupted, fitted, union)
        result = dict(changed_values=len(changes), changed_records=changes.unique_id.nunique(),
            changes_by_field=changes.groupby('field').size().to_dict(),
            perturbed_input_sha256=hashlib.sha256(corrupted.to_csv(index=False).encode()).hexdigest(), modes={})
        changes.to_csv(out / (scenario['id'] + '_changes.csv'), index=False)
        for mode, requested, denominator in [('fixed_candidates', original, original_true), ('regenerated_candidates', regenerated, total_true)]:
            p = requested.merge(scored, on=PAIR_KEYS, how='left', validate='one_to_one')
            assert p.match_probability.notna().all()
            y = labels_for(p, split['test'])
            probabilities = {'splink': p.match_probability.to_numpy(),
                **{name: positive_probability(tree, p[features]) for name, tree in trees.items()}}
            candidate_true = int(y.sum())
            result['modes'][mode] = dict(candidate_pairs=len(p), candidate_true_pairs=candidate_true,
                recall_denominator=denominator, blocking_completeness=candidate_true / total_true,
                blocked_true_pairs=total_true-candidate_true,
                methods={name: evaluate(y, probs, denominator, base['evaluation_thresholds']) for name, probs in probabilities.items()})
            saved = p[PAIR_KEYS].copy()
            for name, probs in probabilities.items():
                saved[name] = probs
            saved.to_csv(out / f"{scenario['id']}_{mode}.csv", index=False)
        metrics['scenarios'][scenario['id']] = result
    assert hashlib.sha256(json.dumps(fitted, sort_keys=True).encode()).hexdigest() == fitted_hash
    for name, tree in trees.items():
        assert hashlib.sha256(tree.tree_.threshold.tobytes() + tree.tree_.value.tobytes()).hexdigest() == tree_hashes[name]
    ingest.write_metrics({'experiment.tree_stress': metrics})
    (out / 'metrics.json').write_text(json.dumps(metrics, indent=2, sort_keys=True) + '\n')
    report()


def report():
    m = json.loads((ROOT / 'reports/metrics.json').read_text())['experiment.tree_stress']
    lines = ['# Frozen-model perturbation stress test', '',
        'Only held-out records are perturbed. Training labels, fitted model parameters, tree structures and thresholds stay fixed.',
        'Synthetic error rates are scenario assumptions, not measured operational rates.',
        'Names receive an adjacent-character swap (substitution fallback); DOB receives a configured day offset; identifiers receive one changed digit.',
        'Missingness affects the five comparison fields. Missingness takes precedence over other edits.',
        'Edit rates apply to initially nonmissing values that were not made missing. Already-missing values remain missing.',
        'The fixed-candidate mode measures classification recall among original true candidates; regenerated mode measures end-to-end recall over all true pairs.',
        'Splink parameters are frozen but test-population term frequencies are recomputed for each scenario.', '',
        '| Scenario | Mode | Blocking completeness | Model | Precision at 0.5 | Recall at 0.5 | F1 at 0.5 |',
        '|---|---|---|---|---|---|---|']
    fmt = lambda v: f'{v:.4f}' if v is not None else 'undefined'
    for scenario, result in m['scenarios'].items():
        for mode, values in result['modes'].items():
            for name, evaluation in values['methods'].items():
                row = evaluation['thresholds']['0.5']
                lines.append(f"| {scenario} | {mode} | {fmt(values['blocking_completeness'])} | {name} | {fmt(row['precision'])} | {fmt(row['recall'])} | {fmt(row['f1'])} |")
    lines += ['', '## Settings and change counts', '', '```json', json.dumps({
        'settings': m['stress_settings'], 'changes': {s: {k: v for k, v in r.items() if k != 'modes'} for s, r in m['scenarios'].items()}}, indent=2), '```', '',
        'One previously inspected entity split, one perturbation seed; still derived from Febrl and not independent real-world validation.',
        'Identities are held constant under edits. Digit substitutions can accidentally collide with other identifiers.',
        'Scores from class-weighted trees are not calibrated probabilities. No model is promoted into the main pipeline.',
        'All thresholds, blocking counts and model diagnostics are preserved in the metrics ledger.']
    (HERE / 'stress_report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
