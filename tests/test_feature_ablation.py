import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from retail_recommender import ablation
from retail_recommender.data import FinalTestAccessError
from retail_recommender.ablation_statistics import paired_contrasts, ranks_and_tie_bounds
from retail_recommender.ablation_evaluation import score_model


class AblationGuards(unittest.TestCase):
    def test_family_removal_covers_schema_and_preserves_original_order(self):
        variants = ablation.CONFIG['variants']
        self.assertEqual(len(variants), 10)
        self.assertEqual(ablation.retained_features(variants[0]), ablation.FEATURES)
        for variant in variants[1:8]:
            removed = set(ablation.CONFIG['families'][variant['drop_families'][0]])
            kept = ablation.retained_features(variant)
            self.assertEqual(kept, [f for f in ablation.FEATURES if f not in removed])
            self.assertFalse(removed & set(kept))
        self.assertEqual(ablation.retained_features(variants[8]), ['fusion_rank'])

    def test_schema_and_empty_or_unknown_family_fail_closed(self):
        with self.assertRaises(ValueError):
            ablation.retained_features({'drop_families': ['unknown']})
        with self.assertRaises(ValueError):
            ablation.retained_features({'keep_families': []})
        with self.assertRaises(ValueError):
            ablation.retained_features({}, {'a': ['x'], 'b': ['x']}, ['x'])
        with self.assertRaises(ValueError):
            ablation.retained_features({}, {'a': ['query_id']}, ['x'])

    def test_final_access_is_rejected_before_any_matrix_io(self):
        with patch('retail_recommender.ablation.verify_matrix') as read:
            with self.assertRaises(FinalTestAccessError):
                ablation.require_split('final_test', evaluation=True)
            read.assert_not_called()
        with self.assertRaises(ValueError):
            ablation.require_split('ranker_train', evaluation=True)

    def test_boundary_ties_expose_fallback_credit_and_preserve_misses(self):
        scores = np.tile([2.] * 9 + [1.] * 3, (3, 1))
        fixed, optimistic, pessimistic, tied = ranks_and_tie_bounds(scores, [10, 12, 0], width=12)
        np.testing.assert_array_equal(fixed, [10, 12, 0])
        np.testing.assert_array_equal(optimistic, [10, 10, 0])
        np.testing.assert_array_equal(pessimistic, [12, 12, 0])
        np.testing.assert_array_equal(tied, [True, True, False])

    def test_paired_removal_losses_weight_sessions_and_handle_degenerate_band(self):
        frame = pd.DataFrame({'session_id': [1]*5 + [2, 3]})
        ranks = {'fusion': np.zeros(7), 'full_reproduction': np.array([1]*5 + [0, 0]),
                 'without_a': np.array([0]*5 + [1, 1]), 'without_b': np.array([1]*5 + [0, 0])}
        result = paired_contrasts(frame, ranks, ['without_a', 'without_b'], replicates=200, seed=13)
        self.assertAlmostEqual(result['variants']['without_a']['hit10_loss_vs_full'], -1/3)
        self.assertAlmostEqual(result['variants']['without_a']['hit10_gain_vs_fusion'], 2/3)
        self.assertEqual(result['variants']['without_b']['loss_simultaneous_95_band'], [0, 0])
        self.assertEqual(result, paired_contrasts(frame, ranks, ['without_a', 'without_b'], replicates=200, seed=13))
        with self.assertRaises(ValueError):
            paired_contrasts(frame, ranks, ['without_a'], replicates=0)

    def test_scoring_uses_retained_columns_and_keeps_full_candidate_groups(self):
        class Booster:
            def predict(self, values, num_threads):
                self_shape = values.shape
                if self_shape != (400, 1):
                    raise AssertionError('An excluded input entered scoring or a group was truncated')
                return values[:, 0]
        model = type('Model', (), {'booster_': Booster()})()
        bundle = {'feature_indexes': [2], 'mean': np.array([0], dtype=np.float32),
                  'scale': np.array([1], dtype=np.float32), 'model': model}
        x = np.zeros((400, 23), dtype=np.float32)
        x[:, 2] = np.tile(np.arange(200, 0, -1), 2)
        first = score_model(bundle, x, np.array([2, 0]))
        x[:, 0] = np.arange(400) * 10000
        second = score_model(bundle, x, np.array([2, 0]))
        np.testing.assert_array_equal(first[0], [2, 0])
        for left, right in zip(first, second):
            np.testing.assert_array_equal(left, right)


if __name__ == '__main__':
    unittest.main()
