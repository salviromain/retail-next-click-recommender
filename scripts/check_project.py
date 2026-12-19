#!/usr/bin/env python3
"""Offline project/evidence checks; never load raw events or score the final test."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
STAGES = ('retrieval_fit', 'ranker_train', 'validation', 'development_stress', 'final_test')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_protocol(config):
    blocks = config['splits']
    previous_end = None
    for stage in STAGES:
        lower = dt.date.fromisoformat(blocks[stage]['start'])
        upper = dt.date.fromisoformat(blocks[stage]['end_exclusive'])
        if lower >= upper or (previous_end and lower != previous_end):
            raise ValueError(f'Overlapping, gapped or empty temporal block: {stage}')
        previous_end = upper
    if blocks['final_test']['start'] != '2014-09-24' or blocks['final_test']['end_exclusive'] != '2014-10-01':
        raise ValueError('The reserved final period changed')
    if blocks['final_test']['scored'] or not blocks['development_stress']['previously_scored']:
        raise ValueError('Final and inspected development status must be explicit')
    if config['retrieval']['candidate_limit'] < max(config['retrieval']['coverage_checkpoints']):
        raise ValueError('Candidate coverage checkpoint exceeds retrieval limit')
    aws = config['aws']
    if sum(aws[k] for k in ('core_demo_allocation_usd', 'optional_one_off_sagemaker_allocation_usd', 'unallocated_reserve_usd')) > aws['additional_total_budget_usd']:
        raise ValueError('Allocations exceed total allowance')
    if aws['additional_total_budget_usd'] != 15 or aws['automatic_cloud_deployment'] or aws['standing_model_endpoint']:
        raise ValueError('Project budget/deployment constraints changed')


def local_links(root):
    errors = []
    files = [root / 'README.md'] + sorted((root / 'docs').glob('*.md')) + [root / 'infra/aws/README.md']
    for path in files:
        # Code fences contain paths/examples, not rendered links.
        body = re.sub(r'```.*?```', '', path.read_text(), flags=re.S)
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', body):
            if target.startswith(('https://', 'http://', 'mailto:', '#')):
                continue
            destination = unquote(target.split('#', 1)[0]).strip('<>')
            if destination and not (path.parent / destination).resolve().exists():
                errors.append(f'{path.relative_to(root)} -> {target}')
    if errors:
        raise ValueError('Broken local links: ' + '; '.join(errors))
    return len(files)


def main():
    config = json.loads((ROOT / 'config/recommendation-project.json').read_text())
    validate_protocol(config)
    audit = json.loads((ROOT / 'reports/yoochoose/audit.json').read_text())
    verification = json.loads((ROOT / 'reports/yoochoose/verification.json').read_text())
    assert config['data']['sha256'] == audit['source']['sha256']
    assert audit['config_sha256'] == sha(ROOT / 'config/yoochoose-audit.json')
    assert audit['script_sha256'] == sha(ROOT / 'scripts/audit_yoochoose.py')
    assert verification['audit_sha256'] == sha(ROOT / 'reports/yoochoose/audit.json')
    assert not audit['reserved_final_week_scored']
    assert not verification['reserved_final_week_scored']
    assert not any(verification['session_overlap_counts'].values())
    baseline_config = ROOT / 'config/local-baselines.json'
    if baseline_config.exists():
        settings = json.loads(baseline_config.read_text())
        report = ROOT / 'reports/recommendation' / settings['run_id']
        if (report / 'verification.json').exists():
            dataset = json.loads((report / 'dataset.json').read_text())
            fit = json.loads((report / 'fit.json').read_text())
            checked = json.loads((report / 'verification.json').read_text())
            assert dataset['experiment_config_sha256'] == sha(baseline_config)
            assert dataset['project_config_sha256'] == sha(ROOT / 'config/recommendation-project.json')
            assert dataset['data_code_sha256'] == sha(ROOT / 'src/retail_recommender/data.py')
            assert fit['model_code_sha256'] == sha(ROOT / 'src/retail_recommender/baselines.py')
            assert checked['dataset_manifest_sha256'] == sha(report / 'dataset.json')
            assert checked['fit_manifest_sha256'] == sha(report / 'fit.json')
            assert checked['selection_manifest_sha256'] == sha(report / 'baseline-selection.json')
            assert checked['training_export_manifest_sha256'] == sha(report / 'training-export.json')
            assert not checked['final_scored']
            assert checked['final_events_in_snapshot'] == checked['final_targets_in_snapshot'] == 0
            for split in settings['evaluation_splits']:
                scores = json.loads((report / (split + '.json')).read_text())
                assert scores['evaluation_code_sha256'] == sha(ROOT / 'src/retail_recommender/evaluation.py')
                assert not scores['final_accessed']
    refresh_path = ROOT / 'config/retrieval-refresh.json'
    if refresh_path.exists():
        refresh = json.loads(refresh_path.read_text())
        report = ROOT / 'reports/recommendation' / refresh['run_id']
        if (report / 'verification.json').exists():
            fitted = json.loads((report / 'fit.json').read_text())
            checked = json.loads((report / 'verification.json').read_text())
            assert fitted['refresh_config_sha256'] == sha(refresh_path)
            assert fitted['reference_settings_sha256'] == sha(ROOT / 'config/local-baselines.json')
            assert fitted['refresh_code_sha256'] == sha(ROOT / 'src/retail_recommender/refresh.py')
            assert fitted['baseline_code_sha256'] == sha(ROOT / 'src/retail_recommender/baselines.py')
            assert checked['fit_manifest_sha256'] == sha(report / 'fit.json')
            assert checked['snapshots_verified'] == len(fitted['snapshots'])
            assert not checked['final_accessed']
            assert checked['final_event_rows'] == checked['final_target_rows'] == 0
            for snapshot in fitted['snapshots']:
                cutoff = dt.datetime.fromisoformat(snapshot['cutoff_exclusive'])
                assert cutoff < dt.datetime.fromisoformat('2014-09-24')
                assert dt.datetime.fromisoformat(snapshot['maximum_historical_end']) < cutoff
                assert dt.datetime.fromisoformat(snapshot['minimum_assigned_session_start']) >= cutoff
                assert snapshot['assigned_session_overlap'] == 0
            for relative, digest in fitted['reference_report_hashes'].items():
                assert sha(ROOT / relative) == digest
            for split, digest in checked['result_sha256'].items():
                assert sha(report / (split + '.json')) == digest
    ranking_path = ROOT / 'config/learned-reranking.json'
    if ranking_path.exists():
        ranking = json.loads(ranking_path.read_text())
        report = ROOT / 'reports/recommendation' / ranking['run_id']
        if (report / 'verification.json').exists():
            fitted = json.loads((report / 'models.json').read_text())
            selected = json.loads((report / 'selection.json').read_text())
            checked = json.loads((report / 'verification.json').read_text())
            assert fitted['config_sha256'] == selected['config_sha256'] == sha(ranking_path)
            assert fitted['model_code_sha256'] == selected['model_code_sha256'] == sha(ROOT / 'src/retail_recommender/reranking_models.py')
            assert checked['models_manifest_sha256'] == selected['models_manifest_sha256'] == sha(report / 'models.json')
            assert checked['selection_sha256'] == sha(report / 'selection.json')
            assert checked['validation_sha256'] == selected['validation_sha256'] == sha(report / 'validation.json')
            assert checked['stress_sha256'] == sha(report / 'development_stress.json')
            assert checked['verifier_code_sha256'] == sha(ROOT / 'scripts/verify_learned_reranking.py')
            assert checked['feature_importance_sha256'] == sha(report / 'feature-importance.csv')
            assert len(fitted['models']) == len(ranking['models']) == 6
            assert selected['selected_learner'] in [r['spec']['name'] for r in fitted['models']]
            assert not checked['final_accessed'] and checked['final_event_rows'] == checked['final_target_rows'] == 0
            assert checked['independent_sql_metrics_recomputed'] and checked['additive_explanation_verified']
            assert not selected['stress_scores_opened']
            stress = json.loads((report / 'development_stress.json').read_text())
            assert stress['selection_sha256'] == sha(report / 'selection.json')
            assert not stress['refitted_after_validation'] and stress['coverage_unchanged']
            for split in ('ranker_train', 'validation', 'development_stress'):
                feature = json.loads((report / (split + '-features.json')).read_text())
                verified = json.loads((report / (split + '-features-verified.json')).read_text())
                assert feature['config_sha256'] == sha(ranking_path)
                assert feature['data_code_sha256'] == sha(ROOT / 'src/retail_recommender/reranking_data.py')
                assert verified['feature_manifest_sha256'] == sha(report / (split + '-features.json'))
                assert verified['candidate_rows_verified'] == feature['queries'] * 200
                assert verified['no_positive_injection'] and not verified['final_accessed']
            for relative, digest in fitted['reference_report_hashes'].items():
                assert sha(ROOT / relative) == digest
    count = local_links(ROOT)
    print(f'Protocol, original audit hashes, reserved-test status and {count} documentation files checked. No raw data, network or AWS access.')


if __name__ == '__main__':
    main()
