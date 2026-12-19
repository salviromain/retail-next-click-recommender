"""Local Linux test boundaries and strict comparison fixtures; no Docker calls."""
import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_linux_serving as linux
from verify_linux_package import compare_response


class LinuxServingChecks(unittest.TestCase):
    def test_response_comparison_keeps_ids_types_structure_and_strict_float_tolerance(self):
        expected = {'recommendations': [{'item_id': 20, 'rank': 1, 'score': 1.5,
                                         'signals': {'session_knn': {'rank': 2, 'score': 5.0}}}]}
        compare_response(expected, copy.deepcopy(expected), 1e-10)
        mutations = []
        for key, value in [('item_id', 21), ('item_id', 20.0), ('rank', True),
                           ('score', 1.5000001), ('score', float('nan'))]:
            actual = copy.deepcopy(expected); actual['recommendations'][0][key] = value
            mutations.append(actual)
        actual = copy.deepcopy(expected)
        actual['recommendations'][0]['signals']['session_knn']['score'] += 1e-6
        mutations.append(actual)
        actual = copy.deepcopy(expected); actual['unexpected'] = True; mutations.append(actual)
        for actual in mutations:
            with self.subTest(actual=actual), self.assertRaises(ValueError):
                compare_response(expected, actual, 1e-10)

    def test_final_and_aws_routes_reject_before_docker_or_private_file_access(self):
        for values in [{'final_access_allowed': True}, {'aws_deployment_allowed': True},
                       {'aws_spend_usd': 1}, {'container_network': 'host'},
                       {'source_serving_run': 'frozen-final-evaluation-v5'}]:
            with patch.dict(linux.CONFIG, values), patch.object(linux, 'docker') as docker:
                with self.assertRaises(ValueError):
                    linux.validate()
                docker.assert_not_called()

    def test_remote_engine_rejects_before_engine_operations(self):
        with patch.object(linux, 'docker', return_value=SimpleNamespace(stdout='tcp://remote:2376\n')) as docker:
            with self.assertRaisesRegex(ValueError, 'remote Docker'):
                linux.validate()
            self.assertEqual(docker.call_count, 1)

    def test_container_has_only_readonly_allowlisted_mounts_and_resource_limits(self):
        options = linux.run_options('sha256:fixture', include_golden=True)
        self.assertEqual(options[options.index('--network') + 1], 'none')
        self.assertIn('--read-only', options)
        self.assertEqual(options[options.index('--user') + 1], '10001:10001')
        self.assertIn('--cap-drop=ALL', options)
        self.assertIn('--security-opt=no-new-privileges', options)
        self.assertEqual(options[options.index('--memory') + 1], '1g')
        mounts = [options[i+1] for i, value in enumerate(options) if value == '--mount']
        self.assertEqual(len(mounts), 5)
        self.assertTrue(all(value.endswith(',readonly') for value in mounts))
        self.assertFalse(any('dst=/workspace' in value or 'dst=/var/run/docker.sock' in value for value in mounts))
        self.assertFalse(any('frozen-final-evaluation' in value or '.aws' in value for value in mounts))


if __name__ == '__main__':
    unittest.main()
