"""Numerical regression/oracle and frozen-policy boundaries; no private data."""
from decimal import Decimal, localcontext
from itertools import permutations
import math
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import numpy as np
from scipy import sparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from retail_recommender.portable_numerics import deterministic_float32_norm, round_binary32
from build_portable_serving import patched_core, validate_policy, CONFIG
from package_local_model import core_source


class PortableNumericsChecks(unittest.TestCase):
    def test_reported_regression_vector_is_backend_independent(self):
        q = np.array([1., 1.0333333015441895, .25, .1666666716337204], dtype=np.float32)
        self.assertEqual(deterministic_float32_norm(q), 1.4690321683883667)
        self.assertNotEqual(deterministic_float32_norm(q), 1.4690320491790771)
        for values in permutations(q.tolist()):
            self.assertEqual(deterministic_float32_norm(values), 1.4690321683883667)

    def test_norm_matches_independent_decimal_graph_for_bounded_query_vectors(self):
        rng = np.random.default_rng(1729)
        def binary32(value):
            return struct.unpack('>f', struct.pack('>f', float(value)))[0]
        for n in range(1, 21):
            for _ in range(10):
                values = rng.uniform(.05, 3.6, size=n).astype(np.float32)
                with localcontext() as context:
                    context.prec = 80
                    total = sum((Decimal.from_float(float(v)) ** 2 for v in values), Decimal(0))
                    rounded = Decimal.from_float(binary32(float(total)))
                    expected = binary32(float(rounded.sqrt()))
                self.assertEqual(deterministic_float32_norm(values), expected)
        self.assertEqual(deterministic_float32_norm([]), 0.)
        self.assertEqual(deterministic_float32_norm([0., -0.]), 0.)
        self.assertEqual(round_binary32(1. + 2.**-24), 1.)  # ties to even
        for value in [float('nan'), float('inf'), -float('inf')]:
            with self.assertRaises(ValueError):
                deterministic_float32_norm([value])

    def test_only_norm_call_changes_and_neighbor_tie_order_is_preserved(self):
        source = core_source()
        scope = {}; exec(patched_core(source), scope)
        matrix = sparse.csr_matrix(np.array([[1, 1, 0], [1, 0, 0],
                                             [0, 1, 1], [1, 1, 0]], dtype=np.float32))
        zero = sparse.csr_matrix((3, 3), dtype=np.float32)
        model = scope['BehavioralModels']([10, 20, 30], [10, 20, 30], [3, 3, 1], [3, 3, 1],
                                           matrix, [100, 101, 102, 103], {}, {}, zero, zero)
        with patch.object(np.linalg, 'norm', side_effect=AssertionError('Backend norm must not be used')):
            neighbors, similarity = model.session_neighbors([10, 20])
        np.testing.assert_array_equal(neighbors, [3, 0, 2, 1])
        denominator = deterministic_float32_norm(np.array([1., .5], dtype=np.float32))
        expected = [1.5/(math.sqrt(2)*denominator), 1.5/(math.sqrt(2)*denominator),
                    1/(math.sqrt(2)*denominator), .5/denominator]
        np.testing.assert_array_equal(similarity, expected)
        with self.assertRaisesRegex(ValueError, 'one and only one'):
            patched_core(source.replace('np.linalg.norm(query)', 'math.sqrt(1.25)'))
        with self.assertRaisesRegex(ValueError, 'Unexpected norm'):
            patched_core(source.replace('np.linalg.norm(query)', 'np.linalg.norm(query, ord=2)'))

    def test_original_thresholds_and_local_boundaries_cannot_be_relaxed(self):
        for values in [{'score_absolute_tolerance': 1e-9}, {'feature_absolute_tolerance': 1e-5},
                       {'feature_relative_tolerance': 1e-5}, {'final_access_allowed': True},
                       {'aws_deployment_allowed': True}, {'aws_spend_usd': 1},
                       {'exact_candidate_ids_and_order_required': False}]:
            with patch.dict(CONFIG, values), self.assertRaises(ValueError):
                validate_policy()


if __name__ == '__main__':
    unittest.main()
