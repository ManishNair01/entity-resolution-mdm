"""Isolated source-data augmentation; no main pipeline changes or new dependencies."""
from pathlib import Path
import sys
import json
import hashlib
import zipfile
import io
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import pandas as pd
import duckdb
import yaml
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.metrics import average_precision_score
from src import blocking, pairs, ingest
from experiments.tree_comparison.run import split_entities, labels_for, score, positive_probability

HERE = Path(__file__).resolve().parent
FEATURES = ['given_exact', 'surname_exact', 'dob_day_exact', 'dob_month_exact', 'dob_year_exact', 'postcode_exact']
UCI_COLUMNS = ['cmp_fname_c1', 'cmp_lname_c1', 'cmp_bd', 'cmp_bm', 'cmp_by', 'cmp_plz']


def exact_feature(left, right):
    """Missing is -1, disagreement 0, exact agreement 1; no double-missing agreement."""
    missing = left.isna() | right.isna() | left.eq('') | right.eq('')
    return np.where(missing, -1, left.eq(right).astype(int)).astype(np.int8)


def uci_features(frame):
    result = pd.DataFrame(index=frame.index)
    for name, col in zip(FEATURES, UCI_COLUMNS):
        value = pd.to_numeric(frame[col], errors='raise')
        result[name] = np.where(value.isna(), -1, value.eq(1).astype(int)).astype(np.int8)
    return result


def load_uci(settings):
    archive = HERE / 'data' / 'donation.zip'
    rng = np.random.default_rng(settings['seed'])
    xs, ys = [], []
    total, total_matches = 0, 0
    # UCI's download may wrap donation.zip or the block zipfiles in an outer ZIP.
    def read_blocks(z):
        nonlocal total, total_matches
        for name in sorted(z.namelist()):
            if name.lower().endswith('.zip'):
                with zipfile.ZipFile(io.BytesIO(z.read(name))) as inner:
                    read_blocks(inner)
            elif name.lower().endswith('.csv') and Path(name).name.startswith('block_'):
                print('Reading UCI ' + name, flush=True)
                with z.open(name) as f:
                    for chunk in pd.read_csv(f, na_values=['?'], chunksize=50000):
                        y = chunk.is_match.astype(str).str.upper().map({'TRUE': 1, 'FALSE': 0})
                        if y.isna().any():
                            raise ValueError('Unexpected UCI target encoding')
                        total += len(chunk)
                        total_matches += int(y.sum())
                        keep = y.eq(1).to_numpy() | (rng.random(len(chunk)) < settings['uci_nonmatch_sample_probability'])
                        xs.append(uci_features(chunk.loc[keep]).reset_index(drop=True))
                        ys.append(y.loc[keep].to_numpy(dtype=int))
    with zipfile.ZipFile(archive) as z:
        read_blocks(z)
    if not xs:
        raise ValueError('No UCI block CSVs found')
    x, y = pd.concat(xs, ignore_index=True), np.concatenate(ys)
    return x, y, dict(total_pairs=total, total_matches=total_matches,
        sampled_pairs=len(y), sampled_matches=int(y.sum()),
        archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest())


def febrl_pairs(frame, rules):
    with duckdb.connect() as con:
        con.register('records', frame)
        query = ' UNION '.join('(' + pairs.pairs_select('records', keys) + ')' for _, keys in rules)
        p = con.execute(f'SELECT * FROM ({query}) ORDER BY unique_id_l, unique_id_r').df()
    values = frame.set_index('unique_id')
    joined = p.join(values.add_suffix('_l'), on='unique_id_l').join(
        values.add_suffix('_r'), on='unique_id_r')
    x = pd.DataFrame(index=joined.index)
    for feature, field in [('given_exact', 'given_name_std'), ('surname_exact', 'surname_std'), ('postcode_exact', 'postcode_std')]:
        x[feature] = exact_feature(joined[field + '_l'], joined[field + '_r'])
    left = pd.to_datetime(joined.date_of_birth_std_l, errors='coerce')
    right = pd.to_datetime(joined.date_of_birth_std_r, errors='coerce')
    for component in ('day', 'month', 'year'):
        x['dob_' + component + '_exact'] = exact_feature(getattr(left.dt, component), getattr(right.dt, component))
    return p, x[FEATURES]


def balanced_weights(y, mass):
    counts = np.bincount(y, minlength=2)
    if (counts == 0).any():
        raise ValueError('Both target classes required')
    return mass / (2 * counts[y])


def fit(x, y, weight, settings):
    return DecisionTreeClassifier(max_depth=settings['max_depth'],
        min_samples_leaf=settings['min_samples_leaf'], random_state=settings['seed']).fit(x, y, sample_weight=weight)


def evaluate(tree, x, y, total_true, threshold):
    probability = positive_probability(tree, x)
    return {**score(y, probability, threshold, total_true),
            'candidate_average_precision': float(average_precision_score(y, probability))}


def main():
    settings = yaml.safe_load((HERE / 'settings.yaml').read_text())
    xu, yu, source = load_uci(settings)
    with duckdb.connect(str(ROOT / 'data/mdm.duckdb'), read_only=True) as con:
        truth = con.execute('SELECT unique_id, true_cluster_id FROM raw_customers ORDER BY unique_id').df()
        clean = con.execute('SELECT * FROM matching_customers ORDER BY unique_id').df()
    partitions = split_entities(truth, settings['seed'], settings['split'])
    data = {}
    rules = blocking.load_rules()
    for name, t in partitions.items():
        frame = clean.loc[clean.unique_id.isin(t.unique_id)]
        p, x = febrl_pairs(frame, rules)
        y = labels_for(p, t)
        ntrue = int(sum(n * (n - 1) // 2 for n in t.groupby('true_cluster_id').size()))
        data[name] = (p, x, y, ntrue)
    _, xf, yf, _ = data['train']
    wf = balanced_weights(yf, len(yf))
    wu = balanced_weights(yu, len(yf))
    trees = {'uci_only': fit(xu, yu, wu, settings), 'febrl_only': fit(xf, yf, wf, settings)}
    mixed = {}
    xmix = pd.concat([xf, xu], ignore_index=True)
    ymix = np.concatenate([yf, yu])
    validation = {}
    _, xv, yv, tv = data['validation']
    for relative in settings['uci_relative_weights']:
        name = str(relative)
        tree = fit(xmix, ymix, np.concatenate([wf, wu * relative]), settings)
        mixed[name] = tree
        validation[name] = evaluate(tree, xv, yv, tv, settings['threshold'])
    # Prefer lower source weight on ties; all decisions precede test scoring.
    chosen = max(validation, key=lambda w: (validation[w]['f1'], -float(w)))
    trees['mixed_selected'] = mixed[chosen]
    metrics = dict(settings=settings, source=source, features=FEATURES,
        selected_uci_relative_weight=float(chosen), validation_weight_search=validation,
        partitions={}, methods={},
        febrl_input_sha256=hashlib.sha256(clean.to_csv(index=False).encode()).hexdigest())
    out = HERE / 'outputs'
    out.mkdir(exist_ok=True)
    for partition, (p, x, y, total) in data.items():
        metrics['partitions'][partition] = dict(records=len(partitions[partition]),
            entities=partitions[partition].true_cluster_id.nunique(), candidate_pairs=len(y),
            candidate_true_pairs=int(y.sum()), true_pairs=total, blocking_completeness=float(y.sum() / total))
    for name, tree in trees.items():
        metrics['methods'][name] = {partition: evaluate(tree, x, y, total, settings['threshold'])
            for partition, (_, x, y, total) in data.items()}
        (out / (name + '.txt')).write_text(export_text(tree, feature_names=FEATURES), encoding='utf-8')
    test_p, test_x, _, _ = data['test']
    saved = test_p.copy()
    for name, tree in trees.items():
        saved[name] = positive_probability(tree, test_x)
    saved.to_csv(out / 'test_predictions.csv', index=False)
    import sklearn
    metrics['sklearn_version'] = sklearn.__version__
    ingest.write_metrics({'experiment.uci_transfer': metrics})
    (out / 'metrics.json').write_text(json.dumps(metrics, indent=2, sort_keys=True) + '\n')
    report()
    print(json.dumps({n: r['test'] for n, r in metrics['methods'].items()}, indent=2))


def report():
    m = json.loads((ROOT / 'reports/metrics.json').read_text())['experiment.uci_transfer']
    lines = ['# UCI source-data augmentation experiment', '',
        'Source: [UCI Record Linkage Comparison Patterns](https://archive.ics.uci.edu/dataset/210/record+linkage+comparison+patterns),',
        'Schmidtmann, Hammer, Sariyar and Gerhold-Ay (2009), DOI 10.24432/C51K6B, CC BY 4.0.', '',
        'All source matches and a fixed random sample of source non-matches train the source model.',
        'Shared features: exact primary given-name and surname component agreement, DOB day/month/year agreement and postcode agreement.',
        'Missing is -1, disagreement is 0, exact agreement is 1. UCI secondary name components, sex and Febrl identifiers are excluded.',
        'UCI primary name components and Febrl full standardized name fields are only approximately aligned.',
        'Each domain gives each class half its domain weight; the source weight is selected by Febrl validation F1 at the fixed cutoff.',
        'This retrains trees on mixed data, rather than fine-tuning an existing tree.', '',
        '| Model | Test precision | Test recall | Test F1 | Candidate AP |', '|---|---|---|---|---|']
    for name, values in m['methods'].items():
        r = values['test']
        lines.append('| ' + name + ' | ' + ' | '.join(f'{r[k]:.4f}' if r[k] is not None else 'undefined'
            for k in ('precision', 'recall', 'f1', 'candidate_average_precision')) + ' |')
    lines += ['', '## Diagnostics', '', '```json', json.dumps(m, indent=2, sort_keys=True), '```', '',
        'The same previously inspected Febrl split is reused: results are exploratory, not a fresh confirmatory benchmark.',
        'Recall includes blocking losses. Class-balanced tree scores are not calibrated probabilities.',
        'The original five-feature tree is a separate reference; it has identifier and fuzzy-name evidence absent here.',
        'No source-domain held-out evaluation was performed; this experiment evaluates transfer to Febrl only.',
        'No dataset or model is connected to the main pipeline.']
    (HERE / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
