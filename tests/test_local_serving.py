"""Serving boundaries/integrity fixtures; real replay is a separate local check."""
import copy
import hashlib
import json
import os
from pathlib import Path
import py_compile
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
from retail_recommender.serving import Recommender, PAYLOAD_FILES, validate_request
from package_local_model import CONFIG, core_source, validate_config


class ServingChecks(unittest.TestCase):
    def test_request_requires_observed_timing_and_rejects_invalid_ids_and_bounds(self):
        invalid = [None, [], {}, {'items': [1]}, {'items': [], 'elapsed_seconds': 0},
                   {'items': [1] * 257, 'elapsed_seconds': 1},
                   {'items': [1], 'elapsed_seconds': 1},
                   {'items': [1, 2], 'elapsed_seconds': -1},
                   {'items': [1, 2], 'elapsed_seconds': float('nan')},
                   {'items': [1, 2], 'elapsed_seconds': float('inf')},
                   {'items': [1, 2], 'elapsed_seconds': 1e10},
                   {'items': [1, 2], 'elapsed_seconds': 10 ** 1000},
                   {'items': [1, 2], 'elapsed_seconds': True},
                   {'items': [1], 'elapsed_seconds': 0, 'target_item': 2}]
        for item in [True, '1', 1.0, 0, -1, 2 ** 63]:
            invalid.append({'items': [item], 'elapsed_seconds': 0})
        for top_k in [0, 11, True, 1.5]:
            invalid.append({'items': [1], 'elapsed_seconds': 0, 'top_k': top_k})
        for request in invalid:
            with self.subTest(request=request), self.assertRaises(ValueError):
                validate_request(request)
        self.assertEqual(validate_request({'items': [9, 8, 9], 'elapsed_seconds': 12.5}),
                         ([9, 8, 9], 12.5, 10))
        self.assertEqual(len(validate_request({'items': [1] * 256, 'elapsed_seconds': 1})[0]), 256)

    def test_package_policy_rejects_final_period_and_aws_routes(self):
        for key, value in [('snapshot_cutoff_exclusive', '2014-09-24'),
                           ('replay_split', 'final_test'), ('final_access_allowed', True),
                           ('aws_deployment_allowed', True), ('aws_spend_usd', 1),
                           ('request_cache', True)]:
            config = copy.deepcopy(CONFIG); config[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_config(config)

    def test_manifest_pin_and_payload_tampering_fail_before_code_loading(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in PAYLOAD_FILES:
                (folder / name).write_bytes(b'fixture, never executable')
            manifest = {'schema_version': 1, 'files': {name: {
                'bytes': (folder / name).stat().st_size,
                'sha256': hashlib.sha256((folder / name).read_bytes()).hexdigest()}
                for name in PAYLOAD_FILES}}
            (folder / 'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'externally pinned'):
                Recommender(folder, '0' * 64)
            # Same length, changed bytes: checking file sizes alone is insufficient.
            (folder / 'core.py').write_bytes(b'X' * (folder / 'core.py').stat().st_size)
            with self.assertRaisesRegex(ValueError, 'integrity check failed: core.py'):
                Recommender(folder)

    def test_response_respects_fusion_ties_and_explicit_unknown_backoff(self):
        model = object.__new__(Recommender)
        model.manifest = {'package_id': 'fixture', 'snapshot': {'cutoff_exclusive': '2014-09-23'}}
        model.manifest_sha256 = 'fixture-pin'
        from types import SimpleNamespace
        model.retriever = SimpleNamespace(item_index={})
        # Non-numeric pool order catches accidental item-ID tie-breaking.
        frame = pd.DataFrame({'candidate_item': [30, 10, 20], 'training_clicks': [0, 3, 2],
                              'candidate_in_prefix': [True, False, False]})
        model._compute = lambda items, elapsed: (frame, None, None, np.array([4., 4., 1.]),
                                                 {'prefix': {30: 1.}, 'popularity': {10: 1., 20: .5}})
        response = model.recommend({'items': [30], 'elapsed_seconds': 0, 'top_k': 2})
        self.assertEqual([r['item_id'] for r in response['recommendations']], [30, 10])
        self.assertEqual(response['fallback'], 'prefix_and_popularity')
        self.assertEqual(response['unknown_prefix_items'], 1)
        self.assertEqual(response['recommendations'][0]['signals'], {'prefix': {'rank': 1, 'score': 1.}})
        self.assertNotIn('session_id', json.dumps(response))

    def test_cached_bytecode_cannot_replace_the_verified_core_source(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in PAYLOAD_FILES:
                (folder / name).write_bytes(b'fixture')
            (folder / 'runtime.py').write_bytes((ROOT / 'src/retail_recommender/serving.py').read_bytes())
            core = folder / 'core.py'
            # A valid cache with matching timestamp/length, but different feature
            # schema. Source-hash verification must cover the code actually run.
            core.write_text('FEATURES = ["cachedxx"]\n')
            os.utime(core, (1000000000, 1000000000))
            py_compile.compile(str(core), doraise=True)
            core.write_text('FEATURES = ["verified"]\n')
            os.utime(core, (1000000000, 1000000000))
            manifest = {'schema_version': 1, 'features': ['verified'], 'files': {name: {
                'bytes': (folder / name).stat().st_size,
                'sha256': hashlib.sha256((folder / name).read_bytes()).hexdigest()}
                for name in PAYLOAD_FILES}}
            (folder / 'manifest.json').write_text(json.dumps(manifest))
            with patch('retail_recommender.serving.np.load', side_effect=RuntimeError('scaler boundary reached')):
                with self.assertRaisesRegex(RuntimeError, 'scaler boundary reached'):
                    Recommender(folder)

    def test_generated_core_has_no_repository_or_training_io_dependencies(self):
        source = core_source()
        compile(source, 'generated-core.py', 'exec')
        self.assertNotIn('from .', source)
        self.assertNotIn('import duckdb', source)
        self.assertNotIn('pickle', source)
        self.assertNotIn('def fit(', source)


if __name__ == '__main__':
    unittest.main()
