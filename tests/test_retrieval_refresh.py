import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import duckdb
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import FinalTestAccessError
from retail_recommender.refresh import historical_sessions, paired_coverage, popularity_ablation, require_split, session_cutoff, validate_cutoff


class RefreshChecks(unittest.TestCase):
    def test_only_strictly_completed_history_enters_snapshot(self):
        con=duckdb.connect()
        frame=pd.DataFrame({'session_id':[1,2,3,4],
            'start_ts':pd.to_datetime(['2014-09-09 10:00','2014-09-09 23:00','2014-09-10 10:00','2014-07-18 10:00']),
            'end_ts':pd.to_datetime(['2014-09-09 11:00','2014-09-10 00:00','2014-09-10 11:00','2014-07-19 11:00'])})
        con.register('fixture',frame)
        con.execute('CREATE TABLE sessions AS SELECT * FROM fixture')
        historical_sessions(con,'2014-09-10')
        self.assertEqual(con.execute('SELECT session_id FROM refresh_history').fetchall(),[(1,)])
        con.close()

    def test_session_start_controls_snapshot_even_across_midnight(self):
        start=pd.Timestamp('2014-09-10 23:59')
        later_prediction=pd.Timestamp('2014-09-11 00:15')
        self.assertEqual(session_cutoff(start),'2014-09-10')
        self.assertLess(pd.Timestamp(session_cutoff(start)),later_prediction)

    def test_final_requests_fail_before_io(self):
        with patch('retail_recommender.refresh.connect_snapshot') as connect:
            with self.assertRaises(FinalTestAccessError):
                require_split('final_test')
            with self.assertRaises(FinalTestAccessError):
                validate_cutoff('2014-09-24')
            connect.assert_not_called()

    def test_ablation_preserves_behavioral_sources_and_does_not_mutate_them(self):
        native={name:{} for name in ['popularity','last_item','transition','time_decay_transition','cooccurrence_cosine','cooccurrence_shrunk','session_knn','prefix','fusion']}
        native['transition']={10:2.0}
        native['popularity']={10:1.0}
        ranks=popularity_ablation(native,np.array([20,30,10]))
        self.assertEqual(ranks['transition'],[10,20,30])
        self.assertEqual(ranks['popularity'],[20,30,10])
        self.assertEqual(native['popularity'],{10:1.0})
        self.assertEqual(native['transition'],{10:2.0})

    def test_paired_coverage_uses_ratio_not_mean_session_for_click_metric(self):
        frame=pd.DataFrame({'session_id':[1,1,1,2]})
        result=paired_coverage(frame,np.array([1,1,1,0]),np.array([0,0,0,1]))
        self.assertEqual(result['click_recall200_difference'],.5)
        self.assertEqual(result['mean_session_recall200_difference'],0)


if __name__=='__main__':
    unittest.main()
