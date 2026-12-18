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
    ablation_path = ROOT / 'config/feature-ablation.json'
    if ablation_path.exists():
        ablation = json.loads(ablation_path.read_text())
        report = ROOT / 'reports/recommendation' / ablation['run_id']
        if (report / 'verification.json').exists():
            inputs = json.loads((report / 'inputs.json').read_text())
            fitted = json.loads((report / 'models.json').read_text())
            checked = json.loads((report / 'verification.json').read_text())
            assert inputs['config_sha256'] == fitted['config_sha256'] == checked['config_sha256'] == sha(ablation_path)
            assert checked['models_sha256'] == sha(report / 'models.json')
            assert fitted['inputs_sha256'] == checked['inputs_sha256'] == sha(report / 'inputs.json')
            assert inputs['fit_code_sha256'] == fitted['fit_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation.py')
            assert checked['verifier_code_sha256'] == sha(ROOT / 'scripts/verify_feature_ablation.py')
            assert checked['importance_sha256'] == sha(report / 'substitution-importances.csv')
            assert len(fitted['models']) == checked['models_verified'] == len(ablation['variants']) == 10
            assert [r['variant'] for r in fitted['models']] == ablation['variants']
            assert fitted['models'][0]['booster_text_sha256'] == inputs['control_booster_text_sha256']
            all_features = [field for family in ablation['families'].values() for field in family]
            assert len(all_features) == len(set(all_features)) == 23
            feature_order = fitted['models'][0]['features']
            assert set(feature_order) == set(all_features) and len(feature_order) == 23
            for record in fitted['models']:
                name = record['variant']['name']
                assert json.loads((report / 'fits' / (name + '.json')).read_text()) == record
                variant = record['variant']
                if 'keep_families' in variant:
                    keep = {field for family in variant['keep_families'] for field in ablation['families'][family]}
                else:
                    removed = {field for family in variant['drop_families'] for field in ablation['families'][family]}
                    keep = set(all_features) - removed
                assert record['features'] == [field for field in feature_order if field in keep]
                assert record['removed_features'] == [field for field in feature_order if field not in keep]
            for relative, digest in inputs['reference_report_and_code_hashes'].items():
                assert sha(ROOT / relative) == digest
            for split, digest in checked['result_hashes'].items():
                scores = json.loads((report / (split + '.json')).read_text())
                assert sha(report / (split + '.json')) == digest
                assert scores['evaluation_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation_evaluation.py')
                assert scores['statistics_code_sha256'] == sha(ROOT / 'src/retail_recommender/ablation_statistics.py')
                assert scores['full_control_ranks_match_every_v3_query'] and scores['all_variants_reported_without_selection']
                assert scores['candidate_coverage_unchanged'] and not scores['final_accessed']
                assert list(scores['variants']) == [v['name'] for v in ablation['variants']]
            assert checked['removed_columns_absent_from_every_fitted_model']
            assert checked['sql_metrics_and_independent_bootstrap_bands_passed']
            assert checked['final_event_rows'] == checked['final_target_rows'] == 0
            assert not checked['final_accessed'] and checked['aws_spend_usd'] == 0
    final_status = 'reserved'
    final_path = ROOT / 'config/final-evaluation.json'
    if final_path.exists():
        final_config = json.loads(final_path.read_text())
        report = ROOT / 'reports/recommendation' / final_config['run_id']
        if (report / 'freeze.json').exists():
            frozen = json.loads((report / 'freeze.json').read_text())
            assert frozen['config_sha256'] == sha(final_path)
            assert frozen['protocol_sha256'] == sha(ROOT / 'docs/final-evaluation-protocol.md')
            assert frozen['preflight_sha256'] == sha(report / 'preflight.json')
            assert not frozen['final_accessed_at_freeze'] and not frozen['ranker_refitted']
            assert frozen['selected_artifact_sha256'] == final_config['selected_artifact_sha256']
            assert frozen['reference_methods'] == ['fusion'] and len(frozen['features']) == 23
            for mapping in [frozen['code_hashes'], frozen['prior_hashes']]:
                for relative, digest in mapping.items():
                    assert sha(ROOT / relative) == digest
            final_status = 'prospectively frozen'
            if (report / 'access.json').exists():
                opened = json.loads((report / 'access.json').read_text())
                assert opened['freeze_sha256'] == sha(report / 'freeze.json')
                assert opened['code_hashes'] == frozen['code_hashes']
                final_status = 'opened under committed freeze; scoring pending'
            if (report / 'dataset.json').exists():
                dataset = json.loads((report / 'dataset.json').read_text())
                assert dataset['freeze_sha256'] == sha(report / 'freeze.json')
                assert dataset['access_sha256'] == sha(report / 'access.json')
                assert dataset['counts']['selected_sessions'] == min(final_config['evaluation_sessions'],dataset['counts']['eligible_sessions'])
            if (report / 'snapshots.json').exists():
                snapshots = json.loads((report / 'snapshots.json').read_text())
                assert snapshots['freeze_sha256'] == sha(report / 'freeze.json')
                assert snapshots['dataset_sha256'] == sha(report / 'dataset.json')
                assert [s['cutoff_exclusive'] for s in snapshots['snapshots']] == final_config['snapshot_cutoffs']
                for snapshot in snapshots['snapshots']:
                    cutoff = dt.datetime.fromisoformat(snapshot['cutoff_exclusive'])
                    assert dt.datetime.fromisoformat(snapshot['maximum_historical_end']) < cutoff
                    assert snapshot['own_session_overlap'] == 0
                    if snapshot['minimum_assigned_start'] is not None:
                        assert dt.datetime.fromisoformat(snapshot['minimum_assigned_start']) >= cutoff
                    assert json.loads((report / 'snapshots' / (snapshot['cutoff_exclusive']+'.json')).read_text()) == snapshot
            if (report / 'result.json').exists():
                result = json.loads((report / 'result.json').read_text())
                assert result['freeze_sha256'] == sha(report / 'freeze.json')
                assert result['dataset_sha256'] == sha(report / 'dataset.json')
                assert result['snapshots_sha256'] == sha(report / 'snapshots.json')
                assert result['scoring_ledger_sha256'] == sha(report / 'scoring-started.json')
                assert result['final_scored_once'] and not result['ranker_refitted']
                assert result['selected_learner'] == final_config['selected_learner'] and result['reference'] == 'fusion'
                assert result['aws_spend_usd'] == 0
                final_status = 'scored once; independent verification pending'
            elif (report / 'scoring-started.json').exists():
                ledger = json.loads((report / 'scoring-started.json').read_text())
                assert ledger['freeze_sha256'] == sha(report / 'freeze.json')
                assert ledger['code_hashes'] == frozen['code_hashes']
                final_status = 'single scoring run started; result pending'
            if (report / 'verification.json').exists():
                checked = json.loads((report / 'verification.json').read_text())
                assert checked['freeze_sha256'] == sha(report / 'freeze.json')
                assert checked['result_sha256'] == sha(report / 'result.json')
                assert checked['dataset_sha256'] == sha(report / 'dataset.json')
                assert checked['snapshots_sha256'] == sha(report / 'snapshots.json')
                assert checked['verifier_code_sha256'] == sha(ROOT / 'scripts/verify_final_evaluation.py')
                assert checked['all_query_ranks_from_saved_scores_verified'] == result['queries']
                assert checked['independent_sql_metrics_and_bootstrap_passed']
                assert checked['previous_runs_and_selected_model_unchanged'] and checked['final_scored_once']
                final_status = 'scored once and independently verified'
    count = local_links(ROOT)
    print(f'Frozen protocols/evidence and {count} documentation files checked. Active final status: {final_status}. No raw data, network or AWS access.')


if __name__ == '__main__':
    main()
