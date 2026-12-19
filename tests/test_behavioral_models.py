import sys
from pathlib import Path
import unittest
import numpy as np
from scipy import sparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.baselines import BehavioralModels, complete_ranking, relation_matrix
from retail_recommender.training import candidate_features


class BehavioralChecks(unittest.TestCase):
    def test_lazy_fallback_is_identical_to_eager_fallback(self):
        rng=np.random.default_rng(2718)
        for _ in range(100):
            native=rng.integers(1,30,size=20).tolist()
            popularity=rng.permutation(40)+1
            expected=list(dict.fromkeys(list(native)+list(popularity)))[:15]
            self.assertEqual(complete_ranking(native,popularity,15),expected)

    def model(self):
        x=sparse.csr_matrix(np.array([[1,1,0],[1,0,1],[0,1,1]],dtype=np.float32))
        co=(x.T@x).tocsr();co.setdiag(0);co.eliminate_zeros()
        support=np.array([2.,2.,2.])
        cosine=relation_matrix(co,support,0)
        shrunk=relation_matrix(co,support,10)
        return BehavioralModels([10,20,30],[10,20,30],[2,2,2],support,x,[101,102,103],{0:(np.array([1]),np.array([2.]))},{0:(np.array([1]),np.array([1.]))},cosine,shrunk)

    def test_binary_cosine_and_shrinkage_have_explainable_values(self):
        model=self.model()
        self.assertAlmostEqual(model.cosine[0,1],.5)
        self.assertAlmostEqual(model.shrunk[0,1],.5/11,places=6)

    def test_session_neighbors_reward_shared_prefix_without_online_updates(self):
        model=self.model()
        before=model.sessions.copy()
        scores=model.nearest([10])
        self.assertEqual(list(scores),[10,20,30])
        self.assertAlmostEqual(scores[10],np.sqrt(2))
        model.rank_all([30,10])
        self.assertEqual((before!=model.sessions).nnz,0)

    def test_unknown_prefix_can_repeat_without_future_catalog_information(self):
        rankings,native=self.model().rank_all([999])
        self.assertEqual(rankings['last_item'][0],999)
        self.assertFalse(native['transition'])
        self.assertFalse(native['session_knn'])
        self.assertEqual(rankings['transition'],[10,20,30])

    def test_inference_has_no_label_argument_and_candidates_are_unique(self):
        model=self.model()
        with self.assertRaises(TypeError):
            model.rank_all([10],target=30)
        rankings,_=model.rank_all([10,10])
        for items in rankings.values():
            self.assertEqual(len(items),len(set(items)))
        explanation=model.explain([10],20)
        self.assertEqual(explanation['training_sessions'],2)
        self.assertEqual(explanation['sources']['transition']['score'],2)

    def test_training_features_use_only_observed_prefix_and_model_support(self):
        model=self.model()
        rankings,native=model.rank_all([10,10])
        features=candidate_features(model,[10,10],12.0,rankings,native)
        row=features.loc[features.candidate_item==10].iloc[0]
        self.assertEqual(row.prefix_occurrences,2)
        self.assertEqual(row.prefix_distance,0)
        self.assertEqual(row.observed_prefix_length,2)
        self.assertNotIn('target_item',features)
        self.assertNotIn('label',features)
        self.assertNotIn('session_length',features)
        with self.assertRaises(TypeError):
            candidate_features(model,[10],0,rankings,native,target_item=30)


if __name__=='__main__':
    unittest.main()
