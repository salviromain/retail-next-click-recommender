#!/usr/bin/env python3
"""Read-only current numerical-fix acceptance; no prediction/Docker/network calls."""
import json

from build_portable_serving import ROOT, CONFIG_PATH, CONFIG, LOCAL, REPORT, SOURCE, LEGACY, sha, validate_policy


def main():
    validate_policy()
    package = json.loads((REPORT / 'package.json').read_text())
    inputs = json.loads((REPORT / 'inputs.json').read_text())
    legacy = json.loads((REPORT / 'legacy-comparison.json').read_text())
    drift = json.loads((REPORT / 'explanation-drift.json').read_text())
    result = json.loads((REPORT / 'result.json').read_text())
    parity = result['parity']; probe = result['exact_response_probe']
    old_package = json.loads((ROOT / 'reports/recommendation' / CONFIG['legacy_serving_run'] / 'package.json').read_text())
    old_build_path = ROOT / 'reports/recommendation' / CONFIG['legacy_linux_run'] / 'build.json'
    old_build = json.loads(old_build_path.read_text())
    assert package['config_sha256'] == inputs['config_sha256'] == result['config_sha256'] == sha(CONFIG_PATH)
    assert package['builder_sha256'] == sha(ROOT / 'scripts/build_portable_serving.py')
    assert package['numerics_sha256'] == sha(ROOT / 'src/retail_recommender/portable_numerics.py')
    assert result['runner_sha256'] == sha(ROOT / 'scripts/test_portable_linux.py')
    assert result['probe_sha256'] == sha(ROOT / 'scripts/probe_portable_responses.py')
    assert result['unchanged_verifier_sha256'] == sha(ROOT / 'scripts/verify_linux_package.py')
    assert result['inputs_sha256'] == sha(REPORT / 'inputs.json')
    assert result['package_sha256'] == sha(REPORT / 'package.json')
    assert result['legacy_image_build_sha256'] == sha(old_build_path)
    assert result['reused_image_id'] == old_build['image_id'] == CONFIG['image_id']
    for name, expected in old_build['build_context_files'].items():
        path = ROOT / ('infra/local-linux/' + name if name in ['Dockerfile', 'requirements.lock'] else 'scripts/' + name)
        assert sha(path) == expected
    assert package['parent_manifest_sha256'] == old_package['manifest_sha256'] == CONFIG['legacy_manifest_sha256']
    for name in package['unchanged_payloads']:
        assert package['files'][name] == old_package['files'][name]
    assert package['original_ranker_sha256'] == 'c0eced95f926898a0a250906ad47c03a4371cdde4f8d3aaa1e764261746e1bcc'
    assert result['package_manifest_sha256'] == inputs['package_manifest_sha256'] == parity['package_manifest_sha256'] == package['manifest_sha256']
    assert inputs['queries'] == parity['queries'] == legacy['queries'] == CONFIG['replay_queries']
    assert parity['candidate_rows'] == 200*CONFIG['replay_queries']
    assert result['passed'] and parity['passed'] and probe['passed']
    for field in ['candidate_order_mismatch_queries', 'candidate_membership_mismatch_queries',
                  'complete_ranking_mismatch_queries', 'feature_mismatch_queries_in_fusion_order',
                  'score_mismatch_queries_in_fusion_order', 'public_response_mismatch_queries',
                  'top10_prediction_mismatch_queries']:
        assert parity[field] == 0
    assert parity['queries_with_bitwise_equal_scores'] == CONFIG['replay_queries']
    assert parity['max_absolute_raw_feature_difference'] == parity['max_absolute_score_difference'] == 0
    assert parity['score_absolute_tolerance'] == CONFIG['score_absolute_tolerance'] == 1e-10
    assert CONFIG['feature_absolute_tolerance'] == CONFIG['feature_relative_tolerance'] == 1e-6
    assert CONFIG['exact_candidate_ids_and_order_required'] and CONFIG['exact_complete_ranking_required']
    assert CONFIG['exact_canonical_response_json_required']
    assert probe['canonical_response_sha256'] == inputs['canonical_response_sha256']
    assert probe['backend_norm_disabled'] and not probe['response_precision_reduced']
    assert legacy['norm_oracle_queries'] == CONFIG['replay_queries'] and legacy['max_norm_oracle_error'] == 0
    assert legacy['legacy_references_preserved'] and not legacy['targets_or_labels_used']
    assert not any(legacy['different_queries_by_field'].values())
    assert legacy['max_aligned_model_score_difference'] == 0 and not drift['model_scores_changed']
    assert result['warm_json_request_ms']['count'] == CONFIG['replay_queries']*CONFIG['warm_passes']
    for record in [package, inputs, legacy, drift, parity, probe, result]:
        assert not record['final_accessed'] and record['aws_spend_usd'] == 0
    for field in ['thresholds_relaxed', 'model_weights_changed', 'old_package_overwritten', 'deployment_performed', 'ranker_refitted']:
        assert not result[field]
    if LOCAL.exists():
        assert sha(LOCAL / 'bundle/manifest.json') == package['manifest_sha256']
        assert sha(LOCAL / 'linux-protocol.json') == inputs['protocol_sha256']
        for name, record in package['files'].items():
            assert sha(LOCAL / 'bundle' / name) == record['sha256']
        for name in package['unchanged_payloads']:
            assert sha(LOCAL / 'bundle' / name) == sha(SOURCE / 'bundle' / name)
        for name, record in inputs['files'].items():
            assert sha(LOCAL / 'golden' / name) == record['sha256']
        for name, record in legacy['legacy_reference_files'].items():
            assert sha(LEGACY / 'golden' / name) == record['sha256']
        assert sha(LOCAL / 'benchmark-raw.json') == result['raw_benchmark_sha256']
    print('Current portable-serving-v3 acceptance PASS: unchanged thresholds/weights, exact recommendation JSON, '
          'zero legacy prediction drift on 1000 requests. No prediction, final-test, Docker or AWS access.')


if __name__ == '__main__':
    main()
