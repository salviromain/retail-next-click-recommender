import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from retail_recommender import ablation
from retail_recommender.data import FinalTestAccessError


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


if __name__ == '__main__':
    unittest.main()
