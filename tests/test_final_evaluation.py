from collections import OrderedDict
import inspect
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from retail_recommender import final_release as release
from retail_recommender.final_data import create_queries, open_data
from retail_recommender.final_retrieval import historical_sessions, fit_snapshot
from retail_recommender.final_metrics import paired, decision
from retail_recommender.final_scoring import evaluate_batch, features_for_prefix, catalog_coverage
from retail_recommender.data import sha


class FinalEvaluationChecks(unittest.TestCase):
    def database(self, rows):
        con = duckdb.connect()
        data = pd.DataFrame(rows, columns=['event_idx', 'session_id', 'ts', 'item', 'category'])
        data['ts'] = pd.to_datetime(data.ts)
        con.register('fixture', data)
        con.execute('CREATE TABLE events AS SELECT * FROM fixture')
        con.execute('''CREATE TABLE sessions AS SELECT session_id,min(ts) AS start_ts,max(ts) AS end_ts,
            count(*) AS clicks FROM events GROUP BY session_id''')
        return con

    def test_missing_release_rejects_before_original_source_is_opened(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(release, 'REPORT', Path(folder)), \
             patch('retail_recommender.final_data.duckdb.connect') as connect:
            with self.assertRaises(PermissionError):
                open_data()
            connect.assert_not_called()

    def test_exclusive_ledger_and_hash_tampering_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'claim.json'
            release.claim_once(path, {'attempt': 1})
            with self.assertRaises(FileExistsError):
                release.claim_once(path, {'attempt': 2})
            frozen = {'claim.json': sha(path)}
            release.assert_hashes(folder, frozen)
            path.write_text('changed')
            with self.assertRaises(ValueError):
                release.assert_hashes(folder, frozen)

    def test_query_rules_do_not_bridge_ties_or_cross_final_boundary(self):
        con = self.database([(1, 1, '2014-09-23 23:59', 10, '0'), (2, 1, '2014-09-24 00:01', 20, '0'),
            (3, 2, '2014-09-24 10:00', 10, '0'), (4, 2, '2014-09-24 10:01', 20, '0'),
            (5, 2, '2014-09-24 10:01', 30, '0'), (6, 2, '2014-09-24 10:02', 40, '0'),
            (7, 2, '2014-09-24 10:03', 50, '0'), (8, 3, '2014-09-24 23:59', 90, '0'),
            (9, 3, '2014-09-25 00:01', 90, '0')])
        create_queries(con, '2014-09-24', '2014-10-01', 50)
        result = con.execute('SELECT session_id,prefix_items,target_item,snapshot_cutoff FROM selected_queries ORDER BY session_id').fetchall()
        self.assertEqual(result, [(2, [10, 20, 30, 40], 50, '2014-09-24'), (3, [90], 90, '2014-09-24')])
        con.close()

    def test_session_sampling_ignores_item_identity_and_keeps_all_prefixes(self):
        rows = []
        for sid in range(1, 8):
            rows.extend([(sid*10+i, sid, f'2014-09-24 10:0{i}', sid*100+i, '0') for i in range(3)])
        con = self.database(rows)
        create_queries(con, '2014-09-24', '2014-10-01', 3)
        before = con.execute('SELECT query_id FROM selected_queries ORDER BY query_id').fetchall()
        self.assertEqual(len(before), 6)
        con.execute('UPDATE events SET item=item+100000')
        create_queries(con, '2014-09-24', '2014-10-01', 3)
        self.assertEqual(before, con.execute('SELECT query_id FROM selected_queries ORDER BY query_id').fetchall())
        con.close()

    def test_snapshot_excludes_future_and_evaluated_sessions(self):
        con = self.database([(1, 1, '2014-09-23 10:00', 10, '0'), (2, 1, '2014-09-23 10:01', 20, '0'),
            (3, 2, '2014-09-23 23:59', 20, '0'), (4, 2, '2014-09-24 00:00', 999, '0'),
            (5, 3, '2014-09-24 10:00', 777, '0'), (6, 3, '2014-09-24 10:01', 888, '0')])
        model, info = fit_snapshot(con, '2014-09-24')
        self.assertEqual(model.session_ids.tolist(), [1])
        self.assertEqual(model.items.tolist(), [10, 20])
        self.assertLess(pd.Timestamp(info['maximum_historical_end']), pd.Timestamp('2014-09-24'))
        with self.assertRaises(ValueError):
            historical_sessions(con, '2014-10-01')
        con.close()

    def test_labels_are_not_read_until_predictions_exist(self):
        state = {'predicted': False}
        class Row:
            def __init__(self, sid, label):
                self.query_id = f'{sid}:1'; self.session_id = sid; self.position = 1; self._label = label
                self.prefix_items = np.array([200]); self.elapsed_seconds = 0
                self.session_start = self.prediction_time = pd.Timestamp('2014-09-24 10:00')
                self.session_end = self.target_time = pd.Timestamp('2014-09-24 10:01')
                self.snapshot_cutoff = '2014-09-24'
            @property
            def target_item(self):
                if not state['predicted']:
                    raise AssertionError('Label inspected before predictions')
                return self._label
        def predict(bundle, values):
            state['predicted'] = True
            return np.tile(np.arange(200, 0, -1), (2, 1))
        model = SimpleNamespace(item_index={201: 0}, counts=np.array([5]))
        feature = (np.arange(200, 400), np.zeros((200, 23), dtype=np.float32))
        with patch('retail_recommender.final_scoring.features_for_prefix', return_value=feature), \
             patch('retail_recommender.final_scoring.predict_selected', side_effect=predict):
            out, _ = evaluate_batch([Row(1, 201), Row(2, 999)], model, {}, OrderedDict())
        np.testing.assert_array_equal(out.learner_rank, [2, 0])
        np.testing.assert_array_equal(out.fusion_rank, [2, 0])
        self.assertNotIn('target', inspect.signature(features_for_prefix).parameters)

    def test_catalog_coverage_uses_actual_recommendations_and_fixed_ties(self):
        with tempfile.TemporaryDirectory() as folder:
            con = duckdb.connect()
            data = pd.DataFrame({'pool_items': [list(range(1, 201))]*2,
                'learned_scores': [list(range(200, 0, -1)), list(range(1, 201))]})
            con.register('fixture', data)
            path = Path(folder) / 'predictions.parquet'
            con.execute('COPY fixture TO ? (FORMAT PARQUET)', [str(path)])
            result = catalog_coverage(con, path, np.arange(1, 201))
            self.assertEqual(result['fusion']['unique_top10_items'], 10)
            self.assertEqual(result['learner']['unique_top10_items'], 20)
            con.close()

    def test_primary_weights_sessions_and_replication_does_not_imply_strong_target(self):
        frame = pd.DataFrame({'session_id': [1, 1, 1, 2], 'target_item': [5]*4, 'last_item': [1]*4})
        result = paired(frame, np.array([1, 2, 0, 0]), np.array([1, 0, 0, 1]), replicates=200)
        self.assertAlmostEqual(result['mean_session_hit10_difference']['difference'], -1/3)
        result['mean_session_hit10_difference'] = {'difference': .016, 'percentile_95_interval': [.012, .02]}
        result['mean_session_mrr_relative_change']['difference'] = .03
        result['different_item_click_hit10_difference']['difference'] = .02
        found = decision(result)
        self.assertTrue(found['gain_holds_directionally'])
        self.assertFalse(found['passes_strong_result_rule'])
        result['mean_session_mrr_relative_change']['difference'] = -.02
        self.assertFalse(decision(result)['gain_holds_directionally'])


if __name__ == '__main__':
    unittest.main()
