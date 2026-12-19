import importlib.util
from pathlib import Path
import sys
import unittest

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from retail_recommender.final_metrics import comparisons

spec = importlib.util.spec_from_file_location('final_verification_checks', ROOT / 'scripts/verify_final_evaluation.py')
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class IndependentFinalMetricChecks(unittest.TestCase):
    def test_sql_and_bootstrap_reproduce_session_weighting_and_misses(self):
        frame = pd.DataFrame({'session_id': [1,1,1,2], 'target_item': [5]*4, 'last_item': [1]*4,
            'learner_rank': [1,2,0,0], 'fusion_rank': [1,0,0,1],
            'target_history_clicks': [10]*4, 'target_in_history': [True]*4,
            'position': [1,2,3,1], 'prediction_time': pd.to_datetime(['2014-09-24']*4)})
        saved = comparisons(frame)
        con = duckdb.connect()
        con.register('predictions', frame)
        verifier.check_metrics(con, saved)
        verifier.check_bootstrap(con, saved['paired'])
        self.assertAlmostEqual(saved['paired']['mean_session_hit10_difference']['difference'], -1/3)
        self.assertEqual(saved['learner']['overall']['click_hit_at_10'], .5)
        con.close()


if __name__ == '__main__':
    unittest.main()
