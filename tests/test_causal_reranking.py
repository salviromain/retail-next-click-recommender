import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import FinalTestAccessError
from retail_recommender.reranking_data import CONFIG, FEATURES, require_split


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


if __name__=='__main__':
    unittest.main()
