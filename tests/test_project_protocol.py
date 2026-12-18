"""Guard against accidental time-split, final-test and budget changes."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_project import validate_protocol


class ProtocolGuards(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'config/recommendation-project.json').read_text())

    def test_overlapping_fit_and_ranker_blocks_are_rejected(self):
        self.config['splits']['ranker_train']['start'] = '2014-08-31'
        with self.assertRaisesRegex(ValueError, 'temporal block'):
            validate_protocol(self.config)

    def test_reservation_cannot_be_silently_consumed(self):
        self.config['splits']['final_test']['scored'] = True
        with self.assertRaisesRegex(ValueError, 'status'):
            validate_protocol(self.config)

    def test_budget_overallocation_is_rejected(self):
        self.config['aws']['core_demo_allocation_usd'] = 11
        with self.assertRaisesRegex(ValueError, 'Allocations'):
            validate_protocol(self.config)


if __name__ == '__main__':
    unittest.main()
