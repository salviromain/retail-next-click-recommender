import datetime as dt
from pathlib import Path
import sys
import unittest

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from audit_yoochoose import clean_events, contained, create_pairs, ranked_candidates, summarize


class YoochooseChecks(unittest.TestCase):
    def test_duplicate_tied_and_future_events(self):
        con = duckdb.connect()
        frame = pd.DataFrame({
            'event_idx': [1, 2, 3, 4, 5, 6], 'session_id': [1, 1, 1, 1, 1, 2],
            'ts': pd.to_datetime(['2014-01-01 10:01', '2014-01-01 10:00', '2014-01-01 10:00', '2014-01-01 10:00', '2014-01-01 10:02', '2014-01-01 10:00']),
            'item': [30, 10, 10, 20, 30, 99], 'category': ['0'] * 6})
        con.register('frame', frame)
        con.execute('CREATE TABLE events AS SELECT * FROM frame')
        clean_events(con)
        con.execute('CREATE TABLE train_sessions AS SELECT 1 AS session_id')
        create_pairs(con, 'train')
        self.assertEqual(con.execute('SELECT count(*) FROM clean').fetchone()[0], 5)
        self.assertEqual(con.execute('SELECT item,next_item FROM train_pairs ORDER BY ts').fetchall(), [(20, 30), (30, 30)])
        con.close()

    def test_entire_session_must_fit_before_boundary(self):
        self.assertTrue(contained(2, 8, 2, 9))
        self.assertFalse(contained(2, 9, 2, 9))
        self.assertFalse(contained(1, 8, 2, 9))

    def test_candidates_have_no_duplicates_and_use_fixed_fallback(self):
        self.assertEqual(ranked_candidates(7, {7: [3, 4]}, [4, 5, 6], limit=4), [3, 4, 5, 6])
        self.assertEqual(ranked_candidates(99, {}, [4, 5], repeat=True), [99, 4, 5])
        self.assertEqual(ranked_candidates(99, {}, [4, 5]), [4, 5])

    def test_macro_session_score_does_not_favor_long_sessions(self):
        pairs = pd.DataFrame({'session_id': [1, 1, 1, 2]})
        result = summarize(pairs, np.array([1, 2, 3, 0]))
        self.assertEqual(result['hit_at_10'], .75)
        self.assertEqual(result['mean_session_hit_at_10'], .5)
        self.assertAlmostEqual(result['mrr_at_10'], (1 + .5 + 1 / 3) / 4)


if __name__ == '__main__':
    unittest.main()
