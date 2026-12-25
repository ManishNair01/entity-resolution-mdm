"""Prepare evaluation-selected evidence; owner writes the explanations.

Uses the isolated label permission. No edits to owner-written src/evaluate.py.
Labels select diagnostic examples only and never enter scoring or chart records.
"""
from pathlib import Path
import sys
import json
import hashlib
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
import duckdb
import yaml
from src import model, blocking, ingest
from experiments.tree_comparison.run import split_entities, labels_for
from experiments.tree_comparison.robustness import true_pairs, evidence_groups
from experiments.tree_comparison.stress import candidates, score_union, PAIR_KEYS

HERE = Path(__file__).resolve().parent


def select_examples(training_predictions, training_truth, test_predictions, test_truth, test_candidates, test_clean, threshold):
    """Deterministic evaluation-only selection; no feedback into model settings."""
    training_y = labels_for(training_predictions, training_truth)
    fp = training_predictions.loc[(training_y == 0) & (training_predictions.match_probability >= threshold)]
    test_y = labels_for(test_predictions, test_truth)
    keys = pd.MultiIndex.from_frame(test_predictions[PAIR_KEYS])
    candidate_keys = pd.MultiIndex.from_frame(test_candidates[PAIR_KEYS])
    survived = keys.isin(candidate_keys)
    fn = test_predictions.loc[(test_y == 1) & survived & (test_predictions.match_probability < threshold)]
    blocked = test_predictions.loc[(test_y == 1) & ~survived]
    groups = evidence_groups(fn, test_clean)
    hard = fn.loc[groups.identifier.eq('disagree') & groups.dob.eq('disagree')]
    examples = {}
    for name, rows, ascending in [('training_false_positive', fp, False),
                                  ('test_scored_false_negative', hard if len(hard) else fn, False),
                                  ('test_blocked_false_negative', blocked, True)]:
        if len(rows):
            examples[name] = rows.sort_values(['match_probability', *PAIR_KEYS], ascending=[ascending, True, True]).iloc[0].to_dict()
    return examples, dict(training_false_positives=len(fp), test_scored_false_negatives=len(fn),
                         test_blocked_false_negatives=len(blocked), hard_test_scored_false_negatives=len(hard))


def main():
    settings = yaml.safe_load((HERE / 'settings.yaml').read_text())
    fitted = json.loads((HERE / 'outputs/splink_0.4.json').read_text())
    fields = [c['output_column_name'] for c in fitted['comparisons']]
    with duckdb.connect(str(ROOT / 'data/mdm.duckdb'), read_only=True) as con:
        truth = con.execute('SELECT unique_id, true_cluster_id FROM raw_customers ORDER BY unique_id').df()
        clean = model.load_input(con, set(fields))
    original = json.loads((HERE / 'outputs/metrics.json').read_text())
    digest = hashlib.sha256(clean.to_csv(index=False).encode()).hexdigest()
    if digest != original['input_sha256']:
        raise ValueError('Current inputs differ from the saved experimental model run')
    split = split_entities(truth, settings['seed'], settings['split'])
    frames = {name: clean.loc[clean.unique_id.isin(t.unique_id)].copy() for name, t in split.items()}
    linker = model.new_linker(frames['train'], fitted)
    training_predictions = linker.inference.predict().as_pandas_dataframe()
    test_candidates = candidates(frames['test'], [keys for _, keys in blocking.load_rules()])
    all_true = true_pairs(split['test'])
    requested = pd.concat([test_candidates, all_true]).drop_duplicates().sort_values(PAIR_KEYS).reset_index(drop=True)
    test_predictions = score_union(frames['test'], fitted, requested)
    selected, counts = select_examples(training_predictions, split['train'], test_predictions, split['test'],
        test_candidates, frames['test'], 0.5)
    if set(selected) != {'training_false_positive', 'test_scored_false_negative', 'test_blocked_false_negative'}:
        raise ValueError('Expected diagnostic categories are unavailable; do not fabricate examples')
    # Ensure test scoring reproduces the existing experimental result.
    baseline = original['runs']['0.4']['partitions']['test']['methods']['splink']['thresholds']['0.5']
    assert counts['test_scored_false_negatives'] + counts['test_blocked_false_negatives'] == baseline['false_negatives']
    output = HERE / 'error_outputs'
    output.mkdir(exist_ok=True)
    numeric = ['match_probability', 'match_weight'] + [c for c in test_predictions.columns if c.startswith(('gamma_', 'bf_'))]
    examples = {}
    for name, row in selected.items():
        examples[name] = dict(unique_id_l=int(row['unique_id_l']), unique_id_r=int(row['unique_id_r']),
            population='train' if name.startswith('training') else 'test',
            survived_blocking=not name.startswith('test_blocked'),
            scores={col: float(row[col]) for col in numeric},
            field_log2_bayes_factors={f: float(np.log2(row['bf_' + f])) for f in fields},
            tf_log2_adjustments={f: float(np.log2(row.get('bf_tf_adj_' + f, 1))) for f in fields},
            values={f: {side: None if pd.isna(row[f + '_' + side]) else row[f + '_' + side] for side in ('l', 'r')} for f in fields})
    metrics = dict(split_seed=settings['seed'], threshold=0.5, counts=counts, examples=examples,
        input_sha256=digest, model_sha256=hashlib.sha256((HERE / 'outputs/splink_0.4.json').read_bytes()).hexdigest())
    ingest.write_metrics({'experiment.error_examples': metrics})
    (output / 'metrics.json').write_text(json.dumps(metrics, indent=2, sort_keys=True) + '\n')
    for name, row in selected.items():
        # Chart gets only scored records, never target columns or cluster labels.
        linker.visualisations.waterfall_chart([row]).save(str(output / (name + '.html')))
    linker.visualisations.match_weights_chart().save(str(output / 'match_weights.html'))
    linker.visualisations.m_u_parameters_chart().save(str(output / 'm_u_parameters.html'))
    write_packet()
    print(json.dumps({'counts': counts, 'examples': {n: {k: v for k, v in r.items() if k != 'values'} for n, r in examples.items()}}, indent=2))


def write_packet():
    m = json.loads((ROOT / 'reports/metrics.json').read_text())['experiment.error_examples']
    lines = ['# Phase 4 experimental error-review packet', '',
        'The model and threshold are unchanged. These are evaluation-selected examples for owner explanation.',
        'The false positive comes from the training population: no test false positives were observed at this cutoff.',
        'The blocked pair is scored retrospectively for diagnosis; that score was unavailable to normal candidate prediction.',
        'Interpretation is owner-written. Do not use these labelled examples to tune this evaluated model.', '',
        '## Available examples', '', '```json', json.dumps(m['counts'], indent=2), '```']
    for name, row in m['examples'].items():
        lines += ['', '## ' + name.replace('_', ' '), '',
            f"Opaque pair: {row['unique_id_l']}, {row['unique_id_r']}. Population: {row['population']}.",
            f"Match probability: {row['scores']['match_probability']:.6f}; match weight: {row['scores']['match_weight']:.6f}.",
            f"Survived blocking: {row['survived_blocking']}.",
            f'[Waterfall chart](error_outputs/{name}.html)', '',
            '| Field | Left | Right | Comparison level | Field log2 Bayes factor | TF log2 adjustment |',
            '|---|---|---|---|---|---|']
        for field, values in row['values'].items():
            scores = row['scores']
            safe = lambda v: str(v).replace('|', '\\|') if v is not None else '(missing)'
            lines.append(f"| {field} | {safe(values['l'])} | {safe(values['r'])} | {int(scores['gamma_' + field])} | {row['field_log2_bayes_factors'][field]:.4f} | {row['tf_log2_adjustments'][field]:.4f} |")
        lines += ['', '**Owner explanation: [TBD]**', '',
            '- Which evidence drove the score above or below the reporting cutoff?',
            '- Which disagreement or missing value matters, and what does the chart show?',
            '- For the blocked pair, why did none of the approved candidate rules retain it?',
            '- What limitation does this example demonstrate, without changing the model based on its label?']
    lines += ['', '[Learned match weights](error_outputs/match_weights.html)',
              '[Learned m/u parameters](error_outputs/m_u_parameters.html)', '',
              'This packet uses the isolated experiment model, not a completed main-flow Phase 4 run.']
    (HERE / 'error_review.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
