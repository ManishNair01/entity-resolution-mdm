"""Five fixed entity splits and evidence-stratified evaluation; no tuning."""
from pathlib import Path
import sys
import json
import hashlib
from dataclasses import replace
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
import duckdb
import yaml
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import average_precision_score
from src import model, blocking, ingest
from experiments.tree_comparison.run import split_entities, labels_for, score, positive_probability

HERE = Path(__file__).resolve().parent


def evidence_groups(pair_frame, clean):
    """One state per field, including missing on either side. IDs only join records."""
    values = clean.set_index('unique_id')
    result = {}
    for field, label in [('soc_sec_id_std', 'identifier'), ('date_of_birth_std', 'dob')]:
        left = pair_frame.unique_id_l.map(values[field])
        right = pair_frame.unique_id_r.map(values[field])
        missing = left.isna() | right.isna() | left.eq('') | right.eq('')
        result[label] = np.where(missing, 'missing', np.where(left.eq(right), 'agree', 'disagree'))
    return pd.DataFrame(result, index=pair_frame.index)


def true_pairs(truth):
    joined = truth.merge(truth, on='true_cluster_id', suffixes=('_l', '_r'))
    return joined.loc[joined.unique_id_l < joined.unique_id_r, ['unique_id_l', 'unique_id_r']].reset_index(drop=True)


def subgroup_masks(groups):
    masks = {}
    for field in ('identifier', 'dob'):
        for state in ('agree', 'disagree', 'missing'):
            masks[f'{field}:{state}'] = groups[field].eq(state).to_numpy()
    for ident in ('agree', 'disagree', 'missing'):
        for dob in ('agree', 'disagree', 'missing'):
            masks[f'identifier:{ident}|dob:{dob}'] = (groups.identifier.eq(ident) & groups.dob.eq(dob)).to_numpy()
    return masks


def evaluate(y, probabilities, total_true, thresholds):
    return {'candidate_average_precision': float(average_precision_score(y, probabilities)) if y.sum() else None,
            'thresholds': {str(t): score(y, probabilities, t, total_true) for t in thresholds}}


def describe(values):
    values = [v for v in values if v is not None]
    return dict(n=len(values), mean=float(np.mean(values)), minimum=float(np.min(values)),
                maximum=float(np.max(values)), standard_deviation=float(np.std(values, ddof=1)) if len(values) > 1 else 0.0) if values else dict(n=0, mean=None, minimum=None, maximum=None, standard_deviation=None)


def main():
    settings = yaml.safe_load((HERE / 'settings.yaml').read_text())
    robustness = yaml.safe_load((HERE / 'robustness.yaml').read_text())
    config = replace(model.load_config(HERE / 'model.yaml'), recall=robustness['prior_recall'])
    fields = [f for f, _ in config.comparisons]
    features = ['gamma_' + f for f in fields]
    rules = [keys for _, keys in blocking.load_rules()]
    with duckdb.connect(str(ROOT / 'data/mdm.duckdb'), read_only=True) as con:
        truth = con.execute('SELECT unique_id, true_cluster_id FROM raw_customers ORDER BY unique_id').df()
        clean = model.load_input(con, set(fields) | {f for keys in rules for f, _ in keys})
    output = HERE / 'robustness_outputs'
    output.mkdir(exist_ok=True)
    runs = {}
    for seed in robustness['split_seeds']:
        print(f'Entity split {seed}: training and evaluating', flush=True)
        partitions = split_entities(truth, seed, settings['split'])
        frames = {name: clean.loc[clean.unique_id.isin(t.unique_id)].copy() for name, t in partitions.items()}
        assert all(set(f.columns) == {'unique_id', *fields} for f in frames.values())
        linker = model.train(frames['train'], config, rules)
        fitted = linker.misc.save_model_to_json()
        predictions = {}
        for name, frame in frames.items():
            scorer = linker if name == 'train' else model.new_linker(frame, fitted)
            p = scorer.inference.predict().as_pandas_dataframe()
            p['unique_id_l'], p['unique_id_r'] = np.minimum(p.unique_id_l, p.unique_id_r), np.maximum(p.unique_id_l, p.unique_id_r)
            predictions[name] = p.sort_values(['unique_id_l', 'unique_id_r']).reset_index(drop=True)
        train = predictions['train']
        targets = {'teacher_tree': (train.match_probability.to_numpy() >= settings['teacher_threshold']).astype(int),
                   'supervised_tree': labels_for(train, partitions['train'])}
        trees = {name: DecisionTreeClassifier(max_depth=settings['max_depth'],
            min_samples_leaf=settings['min_samples_leaf'], class_weight='balanced',
            random_state=settings['seed']).fit(train[features], target) for name, target in targets.items()}
        run = {'untrained_levels': model.untrained_levels(fitted), 'partitions': {}}
        for name, p in predictions.items():
            y = labels_for(p, partitions[name])
            all_true = true_pairs(partitions[name])
            probabilities = {'splink': p.match_probability.to_numpy(),
                **{method: positive_probability(tree, p[features]) for method, tree in trees.items()}}
            run['partitions'][name] = dict(records=len(frames[name]), entities=partitions[name].true_cluster_id.nunique(),
                candidate_pairs=len(p), candidate_true_pairs=int(y.sum()), total_true_pairs=len(all_true),
                blocking_completeness=float(y.sum() / len(all_true)),
                methods={method: evaluate(y, probs, len(all_true), settings['evaluation_thresholds']) for method, probs in probabilities.items()})
            if name == 'test':
                candidate_masks = subgroup_masks(evidence_groups(p, frames[name]))
                true_masks = subgroup_masks(evidence_groups(all_true, frames[name]))
                subgroups = {}
                for group, mask in candidate_masks.items():
                    count_true = int(true_masks[group].sum())
                    count_candidate_true = int(y[mask].sum())
                    subgroups[group] = dict(candidate_pairs=int(mask.sum()), total_true_pairs=count_true,
                        candidate_true_pairs=count_candidate_true, blocked_true_pairs=count_true-count_candidate_true,
                        blocking_completeness=count_candidate_true/count_true if count_true else None,
                        methods={method: evaluate(y[mask], probs[mask], count_true, settings['evaluation_thresholds'])
                                 for method, probs in probabilities.items()})
                run['test_subgroups'] = subgroups
                saved = p[['unique_id_l', 'unique_id_r']].copy()
                for method, probs in probabilities.items():
                    saved[method] = probs
                saved.to_csv(output / f'test_predictions_{seed}.csv', index=False)
        runs[str(seed)] = run
    threshold = str(robustness['summary_threshold'])
    summary = {}
    for method in ('splink', 'teacher_tree', 'supervised_tree'):
        summary[method] = {partition: {metric: describe([r['partitions'][partition]['methods'][method]['thresholds'][threshold][metric] for r in runs.values()])
                                      for metric in ('precision', 'recall', 'f1')} for partition in ('train', 'validation', 'test')}
        summary[method]['train_minus_test'] = {metric: describe([r['partitions']['train']['methods'][method]['thresholds'][threshold][metric] - r['partitions']['test']['methods'][method]['thresholds'][threshold][metric] for r in runs.values()]) for metric in ('recall', 'f1')}
    pooled = {}
    for group in next(iter(runs.values()))['test_subgroups']:
        rows = [run['test_subgroups'][group] for run in runs.values()]
        total = sum(r['total_true_pairs'] for r in rows)
        pooled[group] = dict(true_pair_appearances=total,
            blocked_true_pairs=sum(r['blocked_true_pairs'] for r in rows),
            recalls={method: sum(r['methods'][method]['thresholds'][threshold]['true_positives'] for r in rows) / total if total else None
                     for method in ('splink', 'teacher_tree', 'supervised_tree')})
    metrics = dict(settings=settings, robustness_settings=robustness, runs=runs, summary=summary, pooled_test_subgroups=pooled,
                   input_sha256=hashlib.sha256(clean.to_csv(index=False).encode()).hexdigest())
    ingest.write_metrics({'experiment.tree_robustness': metrics})
    (output / 'metrics.json').write_text(json.dumps(metrics, indent=2, sort_keys=True) + '\n')
    write_report()
    print(json.dumps(summary, indent=2))


def write_report():
    m = json.loads((ROOT / 'reports/metrics.json').read_text())['experiment.tree_robustness']
    threshold = str(m['robustness_settings']['summary_threshold'])
    lines = ['# Five-split robustness checks', '',
        'Model settings are fixed. Only entity assignment changes; Splink sampling and tree random seeds remain fixed.',
        'Central prior-recall assumption is used. No models or thresholds are selected using test labels.',
        'Repeated splits overlap and are exploratory; standard deviations describe variation, not independent confidence intervals.',
        'Class-balanced tree scores are not calibrated match probabilities. Recall includes blocking losses.', '',
        '| Method | Mean train recall | Mean validation recall | Mean test recall | Test recall range | Test recall SD | Mean test precision | Mean test F1 |',
        '|---|---|---|---|---|---|---|---|']
    fmt = lambda v: f'{v:.4f}' if v is not None else 'undefined'
    for method, summary in m['summary'].items():
        r = summary['test']['recall']
        lines.append(f"| {method} | {fmt(summary['train']['recall']['mean'])} | {fmt(summary['validation']['recall']['mean'])} | {fmt(r['mean'])} | {fmt(r['minimum'])}–{fmt(r['maximum'])} | {fmt(r['standard_deviation'])} | {fmt(summary['test']['precision']['mean'])} | {fmt(summary['test']['f1']['mean'])} |")
    lines += ['', '## Every split', '', '| Seed | Method | Train F1 | Validation F1 | Test F1 | Test precision | Test recall |', '|---|---|---|---|---|---|---|']
    for seed, run in m['runs'].items():
        for method in m['summary']:
            rows = {p: run['partitions'][p]['methods'][method]['thresholds'][threshold] for p in ('train', 'validation', 'test')}
            lines.append(f"| {seed} | {method} | {fmt(rows['train']['f1'])} | {fmt(rows['validation']['f1'])} | {fmt(rows['test']['f1'])} | {fmt(rows['test']['precision'])} | {fmt(rows['test']['recall'])} |")
    lines += ['', '## Pooled test subgroup counts', '',
        'Counts pool test appearances across splits; an entity may appear more than once. This is descriptive, not an independent sample.',
        'Marginal and joint groups overlap; do not sum all rows together. Empty groups have undefined recall.', '',
        '| Group | True pair appearances | Blocked true pairs | Splink recall | Teacher-tree recall | Supervised-tree recall |', '|---|---|---|---|---|---|']
    for group, row in m['pooled_test_subgroups'].items():
        recalls = [row['recalls'][method] for method in ('splink', 'teacher_tree', 'supervised_tree')]
        lines.append(f"| {group} | {row['true_pair_appearances']} | {row['blocked_true_pairs']} | " + ' | '.join(fmt(v) for v in recalls) + ' |')
    lines += ['', '## Limits', '',
        'Small train–test gaps support within-Febrl stability but cannot rule out learning generator-specific patterns.',
        'The earlier dataset-wide blocking review means these are not untouched end-to-end benchmarks.',
        'Splink recomputes held-out value frequencies within the scored population; no held-out labels enter Splink.',
        'Splink warns the approved random-pair budget may be too small. Untrained-level diagnostics and all subgroup precision/counts are in the metrics ledger.',
        'Main pipeline, config/model.yaml and src/evaluate.py are unchanged.']
    (HERE / 'robustness_report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
