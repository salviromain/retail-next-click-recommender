import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import FinalTestAccessError
from retail_recommender.reranking_data import CONFIG, FEATURES, require_split
from retail_recommender.reranking_models import target_ranks, transform_features


class CausalRankingChecks(unittest.TestCase):
    def test_final_route_rejected_before_source_access(self):
        with patch('retail_recommender.reranking_data.connect_snapshot') as connect:
            with self.assertRaises(FinalTestAccessError):
                require_split('final_test')
            connect.assert_not_called()

    def test_model_input_schema_excludes_supervision_and_identity(self):
        forbidden={'label','target_item','session_id','query_id','candidate_item','snapshot_cutoff','session_query_weight','pointwise_row_weight'}
        self.assertEqual(len(FEATURES),23)
        self.assertFalse(forbidden&set(FEATURES))
        self.assertEqual(len(CONFIG['models']),6)

    def test_target_ranks_respect_groups_ties_and_retrieval_misses(self):
        score=np.array([[2,2,1],[1,3,2],[9,8,7]])
        result=target_ranks(score,np.array([2,3,0]),width=3)
        np.testing.assert_array_equal(result,[2,2,0])
        with self.assertRaises(ValueError):
            target_ranks(np.array([np.nan,1,2]),np.array([1]),width=3)

    def test_feature_transform_handles_absent_ranks_and_prefix_distance(self):
        raw=np.zeros((2,len(FEATURES)),dtype=np.float32)
        raw[:,FEATURES.index('prefix_distance')]=[-1,0]
        raw[:,FEATURES.index('fusion_rank')]=[0,2]
        transformed=transform_features(raw)
        np.testing.assert_array_equal(transformed[:,FEATURES.index('prefix_distance')],[0,1])
        np.testing.assert_array_equal(transformed[:,FEATURES.index('fusion_rank')],[0,.5])
        self.assertTrue(np.isfinite(transformed).all())


if __name__=='__main__':
    unittest.main()
