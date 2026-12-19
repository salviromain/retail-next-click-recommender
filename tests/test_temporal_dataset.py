import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import duckdb
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import FinalTestAccessError, PROJECT, connect_snapshot, create_temporal_tables, require_development_split
from retail_recommender.baselines import complete_ranking, top_indices
from retail_recommender.evaluation import metrics
import numpy as np


class TemporalDatasetChecks(unittest.TestCase):
    def database(self, rows):
        con=duckdb.connect()
        frame=pd.DataFrame(rows,columns=['event_idx','session_id','ts','item','category'])
        frame['ts']=pd.to_datetime(frame.ts)
        con.register('fixture',frame)
        con.execute('CREATE TABLE events AS SELECT * FROM fixture')
        return con

    def test_final_request_rejected_before_io(self):
        with patch('retail_recommender.data.duckdb.connect') as connect:
            with self.assertRaises(FinalTestAccessError):
                connect_snapshot('final_test')
            connect.assert_not_called()

    def test_ambiguous_endpoints_are_removed_without_bridging(self):
        con=self.database([(1,1,'2014-09-02 10:00',10,'0'),(2,1,'2014-09-02 10:01',20,'0'),(3,1,'2014-09-02 10:01',30,'0'),(4,1,'2014-09-02 10:02',40,'0'),(5,1,'2014-09-02 10:03',50,'0')])
        create_temporal_tables(con,{n:PROJECT['splits'][n] for n in ['retrieval_fit','ranker_train']})
        rows=con.execute('SELECT prefix_items,target_item,position FROM queries').fetchall()
        self.assertEqual(rows,[([10,20,30,40],50,4)])
        con.close()

    def test_boundary_crossing_session_never_enters_fit_or_queries(self):
        con=self.database([(1,1,'2014-08-31 23:59',10,'0'),(2,1,'2014-09-01 00:01',20,'0'),(3,2,'2014-09-02 10:00',10,'0'),(4,2,'2014-09-02 10:01',10,'0')])
        create_temporal_tables(con,{n:PROJECT['splits'][n] for n in ['retrieval_fit','ranker_train']})
        self.assertEqual(con.execute('SELECT count(*) FROM fit_edges').fetchone()[0],0)
        self.assertEqual(con.execute('SELECT session_id,prefix_items,target_item FROM queries').fetchall(),[(2,[10],10)])
        con.close()

    def test_reserved_event_cannot_enter_snapshot_tables(self):
        con=self.database([(1,1,'2014-09-24 00:00',99,'0')])
        with self.assertRaises(FinalTestAccessError):
            create_temporal_tables(con,{'validation':PROJECT['splits']['validation']})
        con.close()

    def test_equal_scores_have_stable_item_id_ties(self):
        ids,scores=top_indices([30,10,20],[1,1,1],2)
        self.assertEqual(ids.tolist(),[10,20])
        self.assertEqual(complete_ranking([30,10],[10,20,30,40],3),[30,10,20])

    def test_misses_stay_in_session_and_click_denominators(self):
        frame=pd.DataFrame({'session_id':[1,1,1,2]})
        out=metrics(frame,np.array([1,2,0,0]))
        self.assertAlmostEqual(out['mean_session_hit_at_10'],1/3)
        self.assertEqual(out['click_hit_at_10'],.5)
        self.assertEqual(out['candidate_recall_at_200'],.5)
        self.assertAlmostEqual(out['click_mrr_at_10'],.375)


if __name__=='__main__':
    unittest.main()
