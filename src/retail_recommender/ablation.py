"""Frozen-input drop-column fits. No raw click reader, final reader or AWS client."""
import datetime as dt
import gc
import hashlib
import importlib.metadata
import json
import pickle
import platform
import subprocess
import time

import duckdb
import lightgbm as lgb
import numpy as np
from threadpoolctl import threadpool_limits

from .data import ROOT, connect_snapshot, sha, write_json
from . import reranking_data as source_data
from . import reranking_models as source_models

CONFIG_PATH = ROOT / 'config/feature-ablation.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
FEATURES = source_data.FEATURES
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
SPLITS = ('ranker_train', 'validation', 'development_stress')


def require_split(split, evaluation=False):
    source_data.require_split(split)
    allowed = CONFIG['evaluation_splits'] if evaluation else SPLITS
    if split not in allowed:
        raise ValueError('Only declared development splits are available')


def retained_features(variant, families=None, features=None):
    """Physically removed columns; preserve original order without introducing inputs."""
    families = CONFIG['families'] if families is None else families
    features = FEATURES if features is None else features
    flat = [field for fields in families.values() for field in fields]
    if len(flat) != len(set(flat)) or set(flat) != set(features):
        raise ValueError('Feature families must partition the exact input schema')
    if 'keep_families' in variant and 'drop_families' in variant:
        raise ValueError('Specify keep or drop, not both')
    named = variant.get('keep_families', variant.get('drop_families', []))
    if any(name not in families for name in named):
        raise ValueError('Unknown feature family')
    if 'keep_families' in variant:
        keep = {field for name in named for field in families[name]}
    else:
        removed = {field for name in named for field in families[name]}
        keep = set(features) - removed
    result = [field for field in features if field in keep]
    if not result:
        raise ValueError('A learner requires at least one retained input')
    return result


def reference_seals():
    paths = list(source_data.REPORT.iterdir())
    paths += [source_data.CONFIG_PATH, ROOT / 'config/retrieval-refresh.json',
              ROOT / 'config/local-baselines.json', ROOT / 'config/recommendation-project.json']
    paths += [ROOT / 'src/retail_recommender' / name for name in
              ('data.py', 'baselines.py', 'evaluation.py', 'training.py', 'refresh.py',
               'reranking_data.py', 'reranking_models.py')]
    paths += [ROOT / 'scripts/verify_learned_reranking.py', ROOT / 'requirements-ranking.txt']
    seals = {str(p.relative_to(ROOT)): sha(p) for p in paths if p.is_file()}
    seals.update(source_data.reference_seals())
    return dict(sorted(seals.items()))


def control_bundle():
    selected = json.loads((source_data.REPORT / 'selection.json').read_text())
    record, bundle = next(source_models.load_models(selected['selected_learner']))
    assert selected['selected_artifact_sha256'] == record['artifact_sha256']
    assert bundle['spec']['name'] == 'lambdarank_leaves15_trees200'
    return record, bundle


def booster_digest(model):
    return hashlib.sha256(model.booster_.model_to_string().encode()).hexdigest()


def prepare():
    path = REPORT / 'inputs.json'
    if path.exists():
        raise FileExistsError('Ablation inputs already sealed; do not replace the run')
    for variant in CONFIG['variants']:
        retained_features(variant)
    assert len(CONFIG['variants']) == 10
    assert len({v['name'] for v in CONFIG['variants']}) == 10
    seals = reference_seals()
    source_data.check_references()
    checked = json.loads((source_data.REPORT / 'verification.json').read_text())
    assert checked['validation_selection_independently_recomputed']
    assert checked['stress_sha256'] == sha(source_data.REPORT / 'development_stress.json')
    record, bundle = control_bundle()
    matrices = {}
    for split in SPLITS:
        require_split(split)
        source_models.verify_export(split)
        folder = source_data.LOCAL / 'matrices' / split
        info = json.loads((folder / 'matrix.json').read_text())
        assert info['model_code_sha256'] == sha(ROOT / 'src/retail_recommender/reranking_models.py')
        assert info['export_manifest_sha256'] == sha(source_data.REPORT / (split + '-features.json'))
        assert info['input_features'] == FEATURES and info['width'] == 200
        for name, digest in info['matrix_files'].items():
            assert sha(folder / name) == digest, (split, name)
        con = duckdb.connect()
        frame = con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id', [str(folder / 'queries.parquet')]).fetchdf()
        con.close()
        assert frame.query_id.is_unique and len(frame) == info['queries']
        assert frame.target_time.max().isoformat() < '2014-09-24'
        x = np.load(folder / 'features.npy', mmap_mode='r')
        y = np.load(folder / 'labels.npy', mmap_mode='r')
        weights = np.load(folder / 'query_weights.npy', mmap_mode='r')
        assert x.shape == (len(frame) * 200, len(FEATURES))
        positions = frame.fusion_rank.to_numpy(dtype=int)
        positive = np.flatnonzero(positions > 0)
        np.testing.assert_array_equal(np.flatnonzero(y), positive * 200 + positions[positive] - 1)
        assert np.all((y == 0) | (y == 1))
        expected = frame.session_query_weight.to_numpy(dtype=np.float32)
        assert np.all(weights.reshape(-1, 200) == expected[:, None])
        if split == 'ranker_train':
            assert len(frame) == 43636 and np.all(positions > 0)
            mean, scale = source_models.scale_statistics(x)
            np.testing.assert_array_equal(mean, bundle['mean'])
            np.testing.assert_array_equal(scale, bundle['scale'])
        matrices[split] = {'matrix_manifest_sha256': sha(folder / 'matrix.json'),
                           'files': info['matrix_files'], 'queries': len(frame),
                           'candidate_rows': len(y), 'sessions': int(frame.session_id.nunique())}
        print(f'Verified existing {split} matrix: {len(frame):,} queries', flush=True)
    con = connect_snapshot('ranker_train')
    assert con.execute("SELECT count(*) FROM events WHERE ts>='2014-09-24'").fetchall()[0][0] == 0
    assert con.execute("SELECT count(*) FROM queries WHERE target_time>='2014-09-24'").fetchall()[0][0] == 0
    con.close()
    assert reference_seals() == seals
    previous_env = json.loads((source_data.REPORT / 'environment.json').read_text())
    packages = {name: importlib.metadata.version(name) for name in previous_env['packages']}
    assert packages == previous_env['packages'], 'Dependency versions changed since the selected fit'
    LOCAL.mkdir(parents=True, exist_ok=True)
    write_json(path, {'prepared_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
                     'config_sha256': sha(CONFIG_PATH), 'fit_code_sha256': sha(__file__),
                     'fit_launch_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                     'reference_report_and_code_hashes': seals, 'matrices': matrices,
                     'control_artifact_sha256': record['artifact_sha256'],
                     'control_booster_text_sha256': booster_digest(bundle['model']),
                     'preprocessing_statistics_recomputed': True,
                     'environment': {'python': platform.python_version(), 'platform': platform.platform(), 'packages': packages},
                     'final_event_rows': 0, 'final_target_rows': 0, 'final_accessed': False, 'aws_spend_usd': 0.0})


def verified_inputs():
    info = json.loads((REPORT / 'inputs.json').read_text())
    assert info['config_sha256'] == sha(CONFIG_PATH)
    assert info['fit_code_sha256'] == sha(__file__)
    assert info['reference_report_and_code_hashes'] == reference_seals()
    return info


def verify_matrix(split, inputs):
    require_split(split)
    folder = source_data.LOCAL / 'matrices' / split
    sealed = inputs['matrices'][split]
    assert sha(folder / 'matrix.json') == sealed['matrix_manifest_sha256']
    for name, digest in sealed['files'].items():
        assert sha(folder / name) == digest
    return folder


def fit():
    if (REPORT / 'models.json').exists():
        raise FileExistsError('All declared ablation fits are already sealed')
    inputs = verified_inputs()
    folder = verify_matrix('ranker_train', inputs)
    _, original = control_bundle()
    raw = np.load(folder / 'features.npy', mmap_mode='r')
    y = np.load(folder / 'labels.npy', mmap_mode='r')
    weights = np.array(np.load(folder / 'query_weights.npy', mmap_mode='r'), dtype=np.float64)
    weights /= weights.mean()
    groups = np.full(len(y) // 200, 200, dtype=np.int32)
    assert np.all(np.asarray(y).reshape(-1, 200).sum(axis=1) == 1)
    (LOCAL / 'models').mkdir(exist_ok=True)
    (LOCAL / 'work').mkdir(exist_ok=True)
    records = []
    for variant in CONFIG['variants']:
        name = variant['name']
        artifact = LOCAL / 'models' / (name + '.pickle')
        receipt = REPORT / 'fits' / (name + '.json')
        features = retained_features(variant)
        indexes = np.array([FEATURES.index(field) for field in features], dtype=int)
        if receipt.exists():
            record = json.loads(receipt.read_text())
            assert record['config_sha256'] == sha(CONFIG_PATH) and record['fit_code_sha256'] == sha(__file__)
            assert record['inputs_sha256'] == sha(REPORT / 'inputs.json')
            assert record['artifact_sha256'] == sha(artifact) and record['features'] == features
            records.append(record)
            print('Resume already verified fit ' + name, flush=True)
            continue
        if artifact.exists():
            raise FileExistsError('Unsealed model artifact exists; never silently overwrite it')
        started = time.perf_counter()
        scratch = LOCAL / 'work' / (name + '.npy')
        x = np.lib.format.open_memmap(scratch, mode='w+', dtype=np.float32, shape=(len(y), len(features)))
        mean, scale = original['mean'][indexes], original['scale'][indexes]
        for start in range(0, len(y), 100000):
            part = np.asarray(raw[start:start+100000])[:, indexes]
            x[start:start+len(part)] = (part - mean) / scale
        x.flush()
        parameters = dict(source_data.CONFIG['lightgbm'], n_jobs=CONFIG['cpu_threads_per_fit'],
                          random_state=CONFIG['seed'], num_leaves=15, n_estimators=200)
        print(f'Fit {name}: {len(features)} inputs, {len(groups):,} groups', flush=True)
        model_started = time.perf_counter()
        with threadpool_limits(limits=CONFIG['cpu_threads_per_fit']):
            model = lgb.LGBMRanker(**parameters)
            model.fit(x, y, group=groups, sample_weight=weights, feature_name=features)
        model_seconds = time.perf_counter() - model_started
        digest = booster_digest(model)
        if name == 'full_reproduction':
            assert digest == inputs['control_booster_text_sha256'], 'Full model reproduction failed; stop before ablations'
        bundle = {'model': model, 'features': features, 'feature_indexes': indexes.tolist(),
                  'mean': mean, 'scale': scale, 'variant': variant, 'parameters': parameters}
        with artifact.open('wb') as handle:
            pickle.dump(bundle, handle, protocol=pickle.HIGHEST_PROTOCOL)
        record = {'variant': variant, 'features': features, 'removed_features': [f for f in FEATURES if f not in features],
                  'artifact_sha256': sha(artifact), 'artifact_bytes': artifact.stat().st_size,
                  'booster_text_sha256': digest, 'parameters': parameters, 'iterations': int(model.n_estimators_),
                  'fit_seconds': model_seconds, 'preparation_and_fit_seconds': time.perf_counter() - started,
                  'config_sha256': sha(CONFIG_PATH), 'fit_code_sha256': sha(__file__),
                  'inputs_sha256': sha(REPORT / 'inputs.json'), 'final_accessed': False, 'aws_spend_usd': 0.0}
        write_json(receipt, record)
        records.append(record)
        print(json.dumps({'fit': name, 'seconds': model_seconds, 'model_sha256': digest}), flush=True)
        del x, model, bundle
        gc.collect()
        scratch.unlink()
    assert reference_seals() == inputs['reference_report_and_code_hashes']
    write_json(REPORT / 'models.json', {'fitted_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
               'models': records, 'config_sha256': sha(CONFIG_PATH), 'fit_code_sha256': sha(__file__),
               'inputs_sha256': sha(REPORT / 'inputs.json'), 'full_booster_reproduced_exactly': True,
               'no_validation_or_stress_fitting': True, 'final_accessed': False, 'aws_spend_usd': 0.0})


def load_model(record):
    assert record['features'] == retained_features(record['variant'])
    path = LOCAL / 'models' / (record['variant']['name'] + '.pickle')
    assert sha(path) == record['artifact_sha256']
    with path.open('rb') as handle:
        bundle = pickle.load(handle)
    assert bundle['features'] == record['features']
    assert bundle['feature_indexes'] == [FEATURES.index(f) for f in record['features']]
    assert bundle['model'].booster_.feature_name() == bundle['features']
    assert booster_digest(bundle['model']) == record['booster_text_sha256']
    return bundle
