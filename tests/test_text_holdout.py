"""Leakage checks for the locked text-feature comparison."""

from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import test_local_text as text_study


class TextHoldoutChecks(unittest.TestCase):
    def test_masks_identifiers_preserves_failure_language_and_negation(self):
        value=text_study.normalized_text("2018 HONDA CIVIC VIN 1HGCM82633A004352 campaign 19V075000 https://x.test not shifting transmission failed")
        self.assertNotIn("honda",value)
        self.assertNotIn("civic",value)
        self.assertNotIn("2018",value)
        self.assertNotIn("19v075000",value)
        self.assertNotIn("1hgcm82633a004352",value)
        self.assertIn("not shifting transmission failed",value)

    def fixture(self):
        docs=pd.DataFrame({"entity":["e"]*5,"root":["AIR BAGS"]*5,"odi":["a","b","c","d","r"],"available":[2000,2150,2400,2501,2200],"mentions_recall":[False,False,False,False,True],"narrative":["old failure","old warning","unseenfuturetoken","unavailabletoken","recall leak"]})
        panel=pd.DataFrame({"entity":["e","e"],"root":["AIR BAGS","AIR BAGS"],"anchor":[2300,2500],"raw_n365":[2,2]})
        return docs,panel

    def test_text_membership_obeys_lag_and_window(self):
        docs,panel=self.fixture()
        corpus,membership=text_study.corpus_and_membership(docs,panel)
        included0=set(corpus.iloc[membership[0].indices].odi)
        included1=set(corpus.iloc[membership[1].indices].odi)
        self.assertEqual(included0,{"a","b"})
        self.assertEqual(included1,{"b","c"})
        self.assertNotIn("d",set(corpus.odi))
        self.assertNotIn("r",set(corpus.odi))

    def test_holdout_words_do_not_enter_training_vocabulary(self):
        docs,panel=self.fixture()
        corpus,membership=text_study.corpus_and_membership(docs,panel)
        with patch.dict(text_study.CFG["text"],{"min_df":1,"max_df":1.0,"max_features":100}):
            vectorizer,info=text_study.fit_vectorizer(corpus,membership,np.array([0]))
        self.assertNotIn("unseenfuturetoken",vectorizer.vocabulary_)
        self.assertEqual(info["fit_unique_complaints"],2)
        self.assertLessEqual(info["fit_available_date_max"],2300)
        aggregate=text_study.aggregate_text(vectorizer,corpus,membership)
        self.assertEqual(aggregate.shape[0],2)
        np.testing.assert_allclose(np.asarray(aggregate.multiply(aggregate).sum(axis=1)).ravel(),[1,1],rtol=1e-6)

    def test_holdout_followup_buffer_is_mature(self):
        self.assertTrue(text_study.mature_before(text_study.day("2025-08-31"),text_study.day("2026-12-16")+1))
        self.assertFalse(text_study.mature_before(text_study.day("2025-09-30"),text_study.day("2026-12-16")+1))

    def test_campaign_coverage_is_the_selection_priority(self):
        a={"campaigns_caught":3,"average_precision":.01,"precision_at_20":.01}
        b={"campaigns_caught":2,"average_precision":.9,"precision_at_20":.9}
        self.assertGreater(text_study.score_key(a),text_study.score_key(b))

    def test_cannot_retune_after_selection_exists(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            (out/"selection.json").write_text("{}")
            with patch.object(text_study,"OUT",out),patch.object(text_study,"old_inputs") as loader:
                with self.assertRaises(SystemExit):
                    text_study.develop()
                loader.assert_not_called()

    def test_config_change_blocks_holdout_before_loading_data(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            (out/"selection.json").write_text(json.dumps({"config_sha256":"incorrect"}))
            with patch.object(text_study,"OUT",out),patch.object(text_study,"fresh_complaints") as fresh:
                with self.assertRaises(AssertionError):
                    text_study.evaluate()
                fresh.assert_not_called()


if __name__=="__main__":
    unittest.main()
