"""Isolated, entity-disjoint Splink / teacher-tree / supervised-tree experiment.

Ground truth is used for splitting, supervised-tree targets and evaluation only.
No IDs, labels, raw field values or Splink scores enter tree features. Main stages
and database remain unchanged. Run from repository root with .venv Python.
"""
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
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.metrics import average_precision_score
from src import model, blocking, ingest

HERE = Path(__file__).resolve().parent


def split_entities(truth, seed, proportions):
    entities = np.array(sorted(truth.true_cluster_id.unique()))
    np.random.default_rng(seed).shuffle(entities)
    a = int(len(entities) * proportions[0])
    b = a + int(len(entities) * proportions[1])
    groups = dict(zip(('train', 'validation', 'test'),
                      (set(entities[:a]), set(entities[a:b]), set(entities[b:]))))
    assert not (groups['train'] & groups['validation'] or groups['train'] & groups['test']
                or groups['validation'] & groups['test'])
    return {name: truth.loc[truth.true_cluster_id.isin(values)].copy()
            for name, values in groups.items()}


def labels_for(predictions, truth):
    labels = truth.set_index('unique_id').true_cluster_id
    return (predictions.unique_id_l.map(labels).to_numpy()
            == predictions.unique_id_r.map(labels).to_numpy()).astype(int)


def score(y, probabilities, threshold, total_true):
    selected = probabilities >= threshold
    tp = int(np.sum(selected & (y == 1)))
    fp = int(np.sum(selected & (y == 0)))
    fn = int(total_true - tp)  # includes duplicates lost to blocking
    return dict(true_positives=tp, false_positives=fp, false_negatives=fn,
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / total_true if total_true else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


def positive_probability(tree, x):
    result = tree.predict_proba(x)
    return result[:, list(tree.classes_).index(1)] if 1 in tree.classes_ else np.zeros(len(x))


def main():
    settings = yaml.safe_load((HERE / 'settings.yaml').read_text())
    config = model.load_config(HERE / 'model.yaml')
    fields = [field for field, _ in config.comparisons]
    feature_names = ['gamma_' + field for field in fields]
    rules = [keys for _, keys in blocking.load_rules()]
    with duckdb.connect(str(ROOT / 'data/mdm.duckdb'), read_only=True) as con:
        truth = con.execute('SELECT unique_id, true_cluster_id FROM raw_customers ORDER BY unique_id').df()
        clean = model.load_input(con, set(fields) | {f for keys in rules for f, _ in keys})
    partitions = split_entities(truth, settings['seed'], settings['split'])
    frames = {name: clean.loc[clean.unique_id.isin(t.unique_id)].copy()
              for name, t in partitions.items()}
    assert all(set(frame.columns) == {'unique_id', *fields} for frame in frames.values())
    total_true = {name: int(sum(n * (n - 1) // 2 for n in t.groupby('true_cluster_id').size()))
                  for name, t in partitions.items()}
    metrics = {'settings': settings, 'versions': {}, 'partitions': {}, 'runs': {},
               'sampling_warning': 'Splink warns the approved max_pairs budget may be too small; budget unchanged.'}
    import sklearn, splink
    metrics['versions'] = dict(sklearn=sklearn.__version__, splink=splink.__version__)
    for name, t in partitions.items():
        metrics['partitions'][name] = dict(records=len(t), entities=t.true_cluster_id.nunique(),
                                           true_pairs=total_true[name])
    out = HERE / 'outputs'
    out.mkdir(exist_ok=True)
    for recall in settings['prior_recalls']:
        print(f'Prior recall {recall}: training Splink', flush=True)
        linker = model.train(frames['train'], replace(config, recall=recall), rules)
        fitted = linker.misc.save_model_to_json()
        predictions = {}
        for name, frame in frames.items():
            scorer = linker if name == 'train' else model.new_linker(frame, fitted)
            p = scorer.inference.predict().as_pandas_dataframe()
            p['unique_id_l'], p['unique_id_r'] = np.minimum(p.unique_id_l, p.unique_id_r), np.maximum(p.unique_id_l, p.unique_id_r)
            predictions[name] = p.sort_values(['unique_id_l', 'unique_id_r']).reset_index(drop=True)
        train_p = predictions['train']
        x_train = train_p[feature_names]
        targets = {
            'teacher_tree': (train_p.match_probability.to_numpy() >= settings['teacher_threshold']).astype(int),
            'supervised_tree': labels_for(train_p, partitions['train']),
        }
        trees = {}
        for name, target in targets.items():
            tree = DecisionTreeClassifier(max_depth=settings['max_depth'],
                min_samples_leaf=settings['min_samples_leaf'], class_weight='balanced',
                random_state=settings['seed']).fit(x_train, target)
            trees[name] = tree
            (out / f'{name}_{recall}.txt').write_text(export_text(tree, feature_names=feature_names), encoding='utf-8')
        run = {'untrained_levels': model.untrained_levels(fitted),
               'fitted_prior': fitted['probability_two_random_records_match'],
               'train_positive_targets': {n: int(y.sum()) for n, y in targets.items()},
               'partitions': {}}
        for partition in ('validation', 'test'):
            p = predictions[partition]
            y = labels_for(p, partitions[partition])
            probabilities = {'splink': p.match_probability.to_numpy(),
                **{name: positive_probability(tree, p[feature_names]) for name, tree in trees.items()}}
            evaluated = {'candidate_pairs': len(p), 'candidate_true_pairs': int(y.sum()),
                'blocking_completeness': float(y.sum() / total_true[partition]), 'methods': {}}
            saved = p[['unique_id_l', 'unique_id_r']].copy()
            for name, probs in probabilities.items():
                saved[name] = probs
                evaluated['methods'][name] = {
                    'candidate_average_precision': float(average_precision_score(y, probs)),
                    'thresholds': {str(t): score(y, probs, t, total_true[partition])
                                   for t in settings['evaluation_thresholds']}}
            saved.to_csv(out / f'predictions_{partition}_{recall}.csv', index=False)
            run['partitions'][partition] = evaluated
        (out / f'splink_{recall}.json').write_text(json.dumps(fitted, indent=2, sort_keys=True) + '\n')
        metrics['runs'][str(recall)] = run
    metrics['input_sha256'] = hashlib.sha256(clean.to_csv(index=False).encode()).hexdigest()
    # The project metrics ledger is the source for the report; experiment namespace only.
    ingest.write_metrics({'experiment.tree_comparison': metrics})
    (out / 'metrics.json').write_text(json.dumps(metrics, indent=2, sort_keys=True) + '\n')
    write_report()


def write_report():
    metrics = json.loads((ROOT / 'reports/metrics.json').read_text())['experiment.tree_comparison']
    lines = ['# Isolated tree comparison', '',
        'All models train on the same training entities. Validation and test entities are disjoint.',
        'Splink receives no labels. The teacher tree learns Splink predictions; the supervised tree learns training truth.',
        'Trees use the five comparison-level values only. No parameter selection uses test labels.',
        'All blocked training pairs are retained with balanced class weights for trees.',
        'Scores from class-weighted trees are not calibrated probabilities; equal cutoffs are descriptive comparisons.',
        'Splink computes term frequencies within each scored population, so held-out scoring is transductive for value frequencies.',
        'Recall includes true pairs excluded by blocking; average precision covers candidates only.',
        metrics['sampling_warning'], '',
        '| Prior recall assumption | Method | Cutoff | Test precision | Test recall | Test F1 | Candidate AP |',
        '|---|---|---|---|---|---|---|']
    for recall, run in metrics['runs'].items():
        for name, result in run['partitions']['test']['methods'].items():
            for threshold, row in result['thresholds'].items():
                fmt = lambda value: f'{value:.4f}' if value is not None else 'undefined'
                lines.append(f"| {recall} | {name} | {threshold} | {fmt(row['precision'])} | {fmt(row['recall'])} | {fmt(row['f1'])} | {fmt(result['candidate_average_precision'])} |")
    lines += ['', '## Split and training diagnostics', '', '```json',
              json.dumps({'partitions': metrics['partitions'], 'diagnostics': {
                  r: {k: v for k, v in run.items() if k != 'partitions'} for r, run in metrics['runs'].items()}}, indent=2),
              '```', '', 'This is one fixed split of synthetic Febrl data, not evidence of production generalisation.',
              'The existing blocking rules were previously reviewed on this dataset; the holdout is therefore not a fully untouched end-to-end benchmark.',
              'No experiment model is connected to run_pipeline.py.']
    (HERE / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
