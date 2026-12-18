"""Prospective committed release gate; development guards stay unchanged."""
import datetime as dt
import hashlib
import importlib.metadata
import json
from pathlib import Path
import platform
import subprocess

from .data import ROOT, sha, write_json
from . import ablation
from . import reranking_models

CONFIG_PATH = ROOT / 'config/final-evaluation.json'
CONFIG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / 'data/processed/recommendation' / CONFIG['run_id']
REPORT = ROOT / 'reports/recommendation' / CONFIG['run_id']
PROTOCOL = ROOT / 'docs/final-evaluation-protocol.md'
CODE_PATHS = [ROOT / 'src/retail_recommender' / (name + '.py') for name in
              ['final_release', 'final_data', 'final_retrieval', 'final_scoring', 'final_metrics']]
CODE_PATHS += [ROOT / 'scripts/run_final_evaluation.py', ROOT / 'scripts/verify_final_evaluation.py',
               ROOT / 'tests/test_final_evaluation.py']


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def code_hashes():
    return {str(p.relative_to(ROOT)): sha(p) for p in CODE_PATHS}


def prior_hashes():
    result = ablation.reference_seals()
    for path in ablation.REPORT.rglob('*'):
        if path.is_file():
            result[str(path.relative_to(ROOT))] = sha(path)
    for path in [ablation.CONFIG_PATH, ROOT / 'scripts/verify_feature_ablation.py'] + [
            ROOT / 'src/retail_recommender' / (name + '.py') for name in
            ['ablation', 'ablation_evaluation', 'ablation_statistics']]:
        result[str(path.relative_to(ROOT))] = sha(path)
    return dict(sorted(result.items()))


def selected_bundle():
    record, bundle = next(reranking_models.load_models(CONFIG['selected_learner']))
    assert record['artifact_sha256'] == CONFIG['selected_artifact_sha256']
    assert bundle['features'] == ablation.FEATURES and len(bundle['features']) == 23
    return record, bundle


def scaler_hash(bundle):
    return hashlib.sha256(bundle['mean'].tobytes() + bundle['scale'].tobytes()).hexdigest()


def committed(path):
    relative = str(Path(path).relative_to(ROOT))
    result = subprocess.run(['git', 'show', 'HEAD:' + relative], cwd=ROOT, capture_output=True)
    if result.returncode or hashlib.sha256(result.stdout).hexdigest() != sha(path):
        raise ValueError('Release file must match its committed HEAD bytes: ' + relative)


def claim_once(path, value):
    """Exclusive write, including before any protected source read or prediction."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as handle:
        handle.write(json.dumps(value, indent=2, default=str) + '\n')


def assert_hashes(root, expected):
    for relative, digest in expected.items():
        if sha(Path(root) / relative) != digest:
            raise ValueError('Frozen file changed: ' + relative)


def freeze():
    path = REPORT / 'freeze.json'
    if path.exists() or (REPORT / 'access.json').exists():
        raise FileExistsError('This release is already frozen/opened; never replace it')
    preflight_path = REPORT / 'preflight.json'
    preflight = json.loads(preflight_path.read_text())
    assert preflight['code_hashes'] == code_hashes() and preflight['config_sha256'] == sha(CONFIG_PATH)
    assert preflight['all_checks_passed'] and not preflight['final_accessed']
    for sealed in CODE_PATHS + [CONFIG_PATH, PROTOCOL, preflight_path]:
        committed(sealed)
    record, bundle = selected_bundle()
    source_manifest = json.loads((ROOT / 'reports/recommendation/temporal-baselines-v1/dataset.json').read_text())
    package_names = ['duckdb', 'numpy', 'pandas', 'scipy', 'scikit-learn', 'lightgbm', 'threadpoolctl']
    packages = {name: importlib.metadata.version(name) for name in package_names}
    expected_environment = json.loads((ROOT / 'reports/recommendation/causal-learned-reranking-v3/environment.json').read_text())
    assert packages == expected_environment['packages']
    assert CONFIG['selected_reference'] == CONFIG['matched_pool_reference'] == 'fusion'
    value = {'frozen_at_utc': now(), 'run_id': CONFIG['run_id'], 'config_sha256': sha(CONFIG_PATH),
             'protocol_sha256': sha(PROTOCOL), 'code_hashes': code_hashes(),
             'code_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
             'preflight_sha256': sha(preflight_path), 'prior_hashes': prior_hashes(),
             'selected_learner': CONFIG['selected_learner'], 'selected_artifact_sha256': record['artifact_sha256'],
             'scaler_sha256': scaler_hash(bundle), 'features': bundle['features'],
             'reference_methods': ['fusion'], 'ranker_refitted': False,
             'source_audit_database_sha256': source_manifest['source_database_sha256_before'],
             'source_archive_sha256': source_manifest['source_archive_sha256'],
             'development_database_sha256': source_manifest['development_database_sha256'],
             'environment': {'python': platform.python_version(), 'platform': platform.platform(), 'packages': packages},
             'final_accessed_at_freeze': False, 'final_scored_at_freeze': False, 'aws_spend_usd': 0.0}
    claim_once(path, value)
    print('Release freeze written; commit freeze.json before final source access.', flush=True)


def verify_release():
    path = REPORT / 'freeze.json'
    if not path.exists():
        raise PermissionError('A committed prospective freeze is required before final access')
    committed(path)
    value = json.loads(path.read_text())
    if value['config_sha256'] != sha(CONFIG_PATH) or value['protocol_sha256'] != sha(PROTOCOL):
        raise ValueError('Final protocol changed after release freeze')
    assert_hashes(ROOT, value['code_hashes'])
    assert_hashes(ROOT, value['prior_hashes'])
    assert value['code_hashes'] == code_hashes()
    assert value['preflight_sha256'] == sha(REPORT / 'preflight.json')
    record, bundle = selected_bundle()
    assert record['artifact_sha256'] == value['selected_artifact_sha256']
    assert scaler_hash(bundle) == value['scaler_sha256'] and bundle['features'] == value['features']
    for name, version in value['environment']['packages'].items():
        assert importlib.metadata.version(name) == version
    ancestor = subprocess.run(['git', 'merge-base', '--is-ancestor', value['code_revision'], 'HEAD'], cwd=ROOT)
    assert ancestor.returncode == 0
    return value


def stage_start(name, resume=False):
    release = verify_release()
    if (REPORT / 'result.json').exists():
        raise FileExistsError('Final scoring is completed; no open, fit or score restart is permitted')
    path = REPORT / (name + '.json')
    identity = {'freeze_sha256': sha(REPORT / 'freeze.json'), 'code_hashes': release['code_hashes']}
    if path.exists():
        if not resume:
            raise FileExistsError('Stage already started; only explicit identical-freeze technical resume is permitted')
        saved = json.loads(path.read_text())
        assert all(saved[key] == value for key, value in identity.items())
        attempt = len(list((REPORT / 'technical-resumes').glob('*.json'))) + 1
        claim_once(REPORT / 'technical-resumes' / f'{attempt:03d}-{name}.json',
                   {**identity, 'resumed_at_utc': now(), 'stage': name, 'purpose': 'Technical continuation; no design or artifact changes'})
    else:
        if resume:
            raise ValueError('No started stage exists to resume')
        claim_once(path, {**identity, 'started_at_utc': now(), 'stage': name,
                         'freeze_commit': subprocess.check_output(['git', 'log', '-1', '--format=%H', '--',
                                                                  str((REPORT / 'freeze.json').relative_to(ROOT))], cwd=ROOT, text=True).strip(),
                         'final_access_authorized': True, 'aws_spend_usd': 0.0})
    return release
