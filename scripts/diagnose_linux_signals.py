#!/usr/bin/env python3
"""Measure cross-platform differences without changing the package or tolerances."""
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, '/bundle')
import runtime


def main():
    inputs = json.loads(Path('/protocol/inputs.json').read_text())
    model = runtime.Recommender('/bundle', inputs['package_manifest_sha256'])
    requests = json.loads(Path('/golden/requests.json').read_text())
    responses = json.loads(Path('/golden/responses.json').read_text())
    delta = {}; structure_errors = []

    def compare(left, right, path='response'):
        if type(left) is not type(right):
            structure_errors.append(path + ': type'); return
        if isinstance(left, dict):
            if set(left) != set(right):
                structure_errors.append(path + ': keys'); return
            for key in left:
                compare(left[key], right[key], path + '.' + key)
        elif isinstance(left, list):
            if len(left) != len(right):
                structure_errors.append(path + ': length'); return
            for a, b in zip(left, right):
                compare(a, b, path + '[]')
        elif isinstance(left, float):
            delta[path] = max(delta.get(path, 0.), abs(left - right))
        elif left != right:
            structure_errors.append(path + ': value')

    raw_max = 0.; transformed_max = 0.; score_max = 0.; pool_mismatch = 0; ranking_mismatch = 0
    exact_scores = 0; mismatches = []
    with np.load('/golden/expected.npz', allow_pickle=False) as reference:
        pools = reference['pools']; raw = reference['raw']; transformed = reference['transformed']; scores = reference['scores']
        for i, request in enumerate(requests):
            frame, r, t, s, _ = model._compute(request['items'], request['elapsed_seconds'])
            pool_mismatch += int(not np.array_equal(frame.candidate_item.to_numpy(), pools[i]))
            if not np.array_equal(frame.candidate_item.to_numpy(), pools[i]):
                retriever = model.retriever
                neighbors, similarity = retriever.session_neighbors(request['items'])
                native = retriever.all_native(request['items'])
                mismatches.append({'query_index': i, 'prefix_length': len(request['items']),
                    'actual_pool': frame.candidate_item.to_list(), 'reference_pool': pools[i].tolist(),
                    'native': {k: [[int(item), float(score)] for item, score in v.items()] for k,v in native.items()},
                    'neighbors': neighbors.tolist(), 'similarities': similarity.tolist(),
                    'query_norm': float(np.linalg.norm(np.array(list(retriever.prefix_weights(request['items']).values()), dtype=np.float32)))})
            raw_max = max(raw_max, float(np.max(np.abs(r - raw[i]))))
            transformed_max = max(transformed_max, float(np.max(np.abs(t - transformed[i]))))
            score_max = max(score_max, float(np.max(np.abs(s - scores[i]))))
            exact_scores += int(np.array_equal(s, scores[i]))
            ranking_mismatch += int(not np.array_equal(np.argsort(-s, kind='stable'), np.argsort(-scores[i], kind='stable')))
            response = model.recommend(request); response.pop('inference_ms')
            compare(responses[i], response)
    print(json.dumps({'queries': len(requests), 'pool_mismatch_queries': pool_mismatch,
                      'ranking_mismatch_queries': ranking_mismatch, 'queries_with_exact_scores': exact_scores,
                      'max_raw_feature_difference': raw_max, 'max_transformed_feature_difference': transformed_max,
                      'max_model_score_difference': score_max, 'max_response_differences': delta,
                      'private_mismatches': mismatches,
                      'non_float_response_mismatches': len(structure_errors), 'mismatch_examples': structure_errors[:5],
                      'final_accessed': False, 'aws_spend_usd': 0}, allow_nan=False))


if __name__ == '__main__':
    main()
