"""Checks for temporal boundaries and campaign counting in the screening study."""

import datetime as dt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assess_recall_signal as study
from assess_next_campaign import label_next_campaign


def day(value):
    return dt.date.fromisoformat(value).toordinal()


class FeasibilityChecks(unittest.TestCase):
    def test_rolling_window_excludes_future_and_left_boundary(self):
        dates = np.array([20, 21, 30, 31])
        np.testing.assert_array_equal(study.rolling(dates, np.array([30]), 10), [2])
        np.testing.assert_array_equal(study.rolling(dates, np.array([30]), 10, np.array([100, 2, 3, 1000])), [5])

    def test_first_event_preserves_simultaneous_campaigns(self):
        events = pd.DataFrame([
            ("a", "AIR BAGS", "C", 200),
            ("a", "AIR BAGS", "B", 100),
            ("a", "AIR BAGS", "A", 100),
        ], columns=["entity", "root", "campaign", "reported"])
        self.assertEqual(study.first_events(events)[("a", "AIR BAGS")], (100, "A|B"))

    def panel(self, lag=0, cutoff="2020-12-31"):
        config = dict(study.CONFIG, components=["AIR BAGS"], train_years=[2016], validation_years=[2017], test_years=[2018], outcome_cutoff=cutoff)
        complaints = pd.DataFrame([
            ("FORD|ESCAPE|2010", "AIR BAGS", "1", day("2015-12-01"), False, False, False, False, False),
            ("FORD|ESCAPE|2010", "AIR BAGS", "2", day("2016-09-01"), True, True, True, True, False),
            ("HONDA|CIVIC|2010", "AIR BAGS", "3", day("2018-01-01"), False, False, False, False, False),
        ], columns=["entity", "root", "odi", "available", "crash", "fire", "injury", "fatal", "mentions_recall"])
        first = {("FORD|ESCAPE|2010", "AIR BAGS"): (day("2016-07-01"), "X"), ("TOYOTA|CAMRY|2010", "AIR BAGS"): (day("2016-07-01"), "Y")}
        with patch.object(study, "CONFIG", config):
            return study.build_panel(complaints, first, {"exclude_recall_mentions": False, "availability_lag_days": lag})[0]

    def test_future_complaints_and_recall_roster_do_not_leak(self):
        panel = self.panel()
        early = panel.loc[panel.anchor == day("2016-01-31")]
        self.assertEqual(len(early), 1)
        self.assertEqual(early.iloc[0].raw_n365, 1)
        self.assertEqual(early.iloc[0].raw_crash365, 0)
        self.assertEqual(early.iloc[0].y, 1)
        self.assertFalse(panel.entity.str.startswith("TOYOTA").any())
        ford = panel.loc[panel.entity.str.startswith("FORD")]
        self.assertTrue((ford.anchor < day("2016-07-01")).all())

    def test_lag_removes_unavailable_complaints(self):
        panel = self.panel(lag=90)
        self.assertFalse((panel.anchor == day("2016-01-31")).any())
        self.assertTrue((panel.anchor == day("2016-03-31")).any())

    def test_complete_followup_required(self):
        panel = self.panel(cutoff="2019-06-30")
        self.assertTrue((panel.anchor + 365 <= day("2019-06-30")).all())

    def test_repeated_group_alerts_are_one_campaign(self):
        panel = pd.DataFrame({"anchor": [100, 100, 130, 130], "y": [1, 1, 1, 0], "campaign": ["X", "X", "X", ""], "recall_date": [200, 200, 200, 10**9], "raw_n365": [1, 2, 3, 0], "tie": [1, 2, 3, 4]})
        result = study.metrics(panel, np.array([0.9, 0.8, 0.7, 0.1]))
        self.assertEqual(result["true_positive_group_alerts"], 3)
        self.assertEqual(result["campaigns_caught"], 1)
        self.assertEqual(result["distinct_positive_campaigns"], 1)
        self.assertEqual(result["median_first_alert_lead_days_caught_campaigns"], 100)

    def test_next_campaign_uses_future_event_and_only_past_history(self):
        panel = pd.DataFrame({"entity":["a"]*4, "root":["AIR BAGS"]*4, "anchor":[100,150,200,350]})
        events = pd.DataFrame({"entity":["a"]*3,"root":["AIR BAGS"]*3,"campaign":["A","B","C"],"reported":[100,200,300]})
        result = label_next_campaign(panel,events)
        self.assertEqual(result.campaign.tolist(),["B","B","C",""])
        self.assertEqual(result.y.tolist(),[1,1,1,0])
        np.testing.assert_allclose(np.expm1(result.past_campaign_count),[1,1,2,3])
        np.testing.assert_allclose(np.expm1(result.days_since_past_campaign),[0,50,0,50])

    def test_next_campaign_bundles_simultaneous_reports(self):
        panel = pd.DataFrame({"entity":["a","a"],"root":["AIR BAGS","AIR BAGS"],"anchor":[50,100]})
        events = pd.DataFrame({"entity":["a","a"],"root":["AIR BAGS","AIR BAGS"],"campaign":["A","B"],"reported":[100,100]})
        result=label_next_campaign(panel,events)
        self.assertEqual(result.iloc[0].campaign,"A|B")
        self.assertEqual(result.iloc[1].y,0)
        # The stated history proxy counts reporting occasions, not bundled IDs.
        self.assertAlmostEqual(np.expm1(result.iloc[1].past_campaign_count),1)


if __name__ == "__main__":
    unittest.main()
