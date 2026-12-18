"""Explainable frozen behavioral retrieval; inference accepts prefixes, never labels."""
import datetime as dt
from itertools import chain
import json
import pickle
import time

import numpy as np
from scipy import sparse

from .data import LOCAL, REPORT, PROJECT, PROJECT_PATH, SETTINGS, SETTINGS_PATH, connect_snapshot, sha, write_json


def top_indices(ids, scores, k):
    ids, scores = np.asarray(ids), np.asarray(scores)
    keep = np.isfinite(scores) & (scores > 0)
    ids, scores = ids[keep], scores[keep]
    order = np.lexsort((ids, -scores))[:k]
    return ids[order], scores[order]


def complete_ranking(native, popularity, limit):
    seen = set()
    result = []
    for item in chain(native, popularity):
        item = int(item)
        if item not in seen:
            result.append(item)
            seen.add(item)
            if len(result) == limit:
                break
    return result


class BehavioralModels:
    def __init__(self, items, popularity, counts, support, sessions, session_ids, transition, decayed, cosine, shrunk):
        self.items = np.asarray(items, dtype=np.int64)
        self.item_index = {int(item):i for i,item in enumerate(self.items)}
        self.popularity = np.asarray(popularity,dtype=np.int64)
        self.popularity_rank = {int(item):i+1 for i,item in enumerate(self.popularity)}
        self.counts = np.asarray(counts)
        self.support = np.asarray(support)
        self.sessions = sessions
        self.postings = sessions.tocsc()
        self.session_ids = np.asarray(session_ids,dtype=np.int64)
        self.session_lengths = np.diff(sessions.indptr)
        self.transition = transition
        self.decayed = decayed
        self.cosine = cosine
        self.shrunk = shrunk

    def prefix_weights(self, prefix):
        weights = {}
        for distance,item in enumerate(reversed(prefix[-SETTINGS['prefix_context_limit']:]),1):
            index = self.item_index.get(int(item))
            if index is not None:
                weights[index] = weights.get(index,0.0) + 1.0/distance
        return weights

    def relation(self, matrix, prefix):
        weights = self.prefix_weights(prefix)
        if not weights:
            return {}
        indices, values = [], []
        for index,weight in weights.items():
            start,end = matrix.indptr[index:index+2]
            indices.append(matrix.indices[start:end])
            values.append(matrix.data[start:end]*weight)
        if not indices or not sum(len(x) for x in indices):
            return {}
        ids, inverse = np.unique(np.concatenate(indices),return_inverse=True)
        scores = np.bincount(inverse,weights=np.concatenate(values))
        best,values = top_indices(ids,scores,SETTINGS['candidate_limit'])
        return {int(self.items[i]):float(v) for i,v in zip(best,values)}

    def session_neighbors(self, prefix):
        weights = self.prefix_weights(prefix)
        if not weights:
            return np.array([],dtype=np.int32),np.array([],dtype=float)
        cap = SETTINGS['session_knn']['recent_candidate_sessions']
        postings = [self.postings.indices[max(self.postings.indptr[i],self.postings.indptr[i+1]-cap):self.postings.indptr[i+1]] for i in weights]
        candidates = np.unique(np.concatenate(postings))[-cap:]
        if not len(candidates):
            return np.array([],dtype=np.int32),np.array([],dtype=float)
        columns = np.array(list(weights),dtype=np.int32)
        query = np.array(list(weights.values()),dtype=np.float32)
        overlap = np.asarray(self.sessions[candidates][:,columns] @ query).ravel()
        similarity = overlap/(np.sqrt(self.session_lengths[candidates])*np.linalg.norm(query))
        # Similarity first, then recent historical session, deterministic.
        order = np.lexsort((-candidates,-similarity))[:SETTINGS['session_knn']['neighbors']]
        order = order[similarity[order]>0]
        return candidates[order],similarity[order]

    def nearest(self, prefix):
        neighbors, weights = self.session_neighbors(prefix)
        if not len(neighbors):
            return {}
        rows = self.sessions[neighbors]
        values = np.repeat(weights,np.diff(rows.indptr))
        ids,inverse = np.unique(rows.indices,return_inverse=True)
        score = np.bincount(inverse,weights=values)
        ids,score = top_indices(ids,score,SETTINGS['candidate_limit'])
        return {int(self.items[i]):float(v) for i,v in zip(ids,score)}

    def all_native(self, prefix):
        if not prefix:
            raise ValueError('A nonempty observed prefix is required')
        prefix = [int(x) for x in prefix]
        last = self.item_index.get(prefix[-1])
        def row_values(table):
            if last is None or last not in table:
                return {}
            ids,score = table[last]
            return {int(self.items[i]):float(v) for i,v in zip(ids,score)}
        native = {
            'popularity':{int(i):float(1/(r+1)) for r,i in enumerate(self.popularity[:SETTINGS['candidate_limit']])},
            'last_item':{prefix[-1]:1.0},
            'transition':row_values(self.transition),
            'time_decay_transition':row_values(self.decayed),
            'cooccurrence_cosine':self.relation(self.cosine,prefix),
            'cooccurrence_shrunk':self.relation(self.shrunk,prefix),
            'session_knn':self.nearest(prefix),
        }
        native['prefix'] = {item:1.0/(rank+1) for rank,item in enumerate(dict.fromkeys(reversed(prefix[-SETTINGS['prefix_context_limit']:])))}
        fused = {}
        rrf = SETTINGS['fusion']
        for name,weight in rrf['sources'].items():
            for rank,item in enumerate(native[name],1):
                fused[item] = fused.get(item,0.0) + weight/(rrf['rrf_constant']+rank)
        ids,scores = top_indices(list(fused),list(fused.values()),SETTINGS['candidate_limit'])
        native['fusion'] = dict(zip(ids.tolist(),scores.tolist()))
        return native

    def rank_all(self, prefix):
        native = self.all_native(prefix)
        limit = SETTINGS['candidate_limit']
        ranks = {name:complete_ranking(native[name],self.popularity,limit) for name in SETTINGS['models']}
        return ranks,native

    def explain(self, prefix, candidate):
        _,native = self.rank_all(prefix)
        sources = {}
        for name,values in native.items():
            if candidate in values:
                sources[name] = {'rank':list(values).index(candidate)+1,'score':values[candidate]}
        index = self.item_index.get(int(candidate))
        neighbors,weights = self.session_neighbors(prefix)
        supporting = []
        if index is not None:
            for n,w in zip(neighbors,weights):
                items = self.sessions.indices[self.sessions.indptr[n]:self.sessions.indptr[n+1]]
                if index in items:
                    shared = sorted(set(prefix)&set(self.items[items].tolist()))
                    supporting.append({'historical_session_id':int(self.session_ids[n]),'similarity':float(w),'shared_observed_items':shared})
        return {'candidate':int(candidate),'sources':sources,
                'training_clicks':int(self.counts[index]) if index is not None else 0,
                'training_sessions':int(self.support[index]) if index is not None else 0,
                'supporting_historical_neighbors':supporting[:5],
                'warning':'Scores express ranking support, not calibrated probabilities or a semantic product description.'}


def relation_matrix(cooccurrence, support, shrinkage):
    n = len(support)
    indices,values,lengths = [],[],[]
    for i in range(n):
        start,end = cooccurrence.indptr[i:i+2]
        ids = cooccurrence.indices[start:end]
        count = cooccurrence.data[start:end]
        cosine = count/np.sqrt(support[i]*support[ids])
        if shrinkage:
            cosine = cosine*count/(count+shrinkage)
        ids,scores = top_indices(ids,cosine,SETTINGS['candidate_limit'])
        indices.append(ids.astype(np.int32)); values.append(scores.astype(np.float32)); lengths.append(len(ids))
    return sparse.csr_matrix((np.concatenate(values),np.concatenate(indices),np.r_[0,np.cumsum(lengths)]),shape=(n,n))


def fit():
    artifact = LOCAL / 'behavioral-models.pickle'
    if artifact.exists() or (REPORT / 'fit.json').exists():
        raise FileExistsError('Models for this version already exist; do not silently refit')
    start = time.perf_counter()
    con = connect_snapshot('retrieval_fit')
    print('Fitting all retrieval statistics on the complete earlier block',flush=True)
    population = con.execute("""SELECT e.item,count(*) AS clicks FROM events e JOIN sessions s USING(session_id)
        WHERE s.split='retrieval_fit' GROUP BY e.item ORDER BY e.item""").fetchdf()
    items = population.item.to_numpy(dtype=np.int64)
    clicks = population.clicks.to_numpy()
    popularity = items[np.lexsort((items,-clicks))]
    cursor = con.execute("""SELECT e.session_id,list(DISTINCT e.item ORDER BY e.item) AS items
        FROM events e JOIN sessions s USING(session_id) WHERE s.split='retrieval_fit'
        GROUP BY e.session_id,s.end_ts ORDER BY s.end_ts,e.session_id""")
    lengths,columns,session_ids = [],[],[]
    while rows := cursor.fetchmany(100000):
        lengths.extend(len(row[1]) for row in rows)
        session_ids.extend(row[0] for row in rows)
        columns.append(np.searchsorted(items,np.array([item for row in rows for item in row[1]],dtype=np.int64)).astype(np.int32))
    ids = np.concatenate(columns)
    matrix = sparse.csr_matrix((np.ones(len(ids),dtype=np.float32),ids,np.r_[0,np.cumsum(lengths)]),shape=(len(lengths),len(items)))
    matrix.sort_indices()
    support = np.asarray(matrix.sum(axis=0)).ravel().astype(np.float64)
    print(f'Binary historical matrix: {matrix.shape}, {matrix.nnz:,} memberships',flush=True)
    end = PROJECT['splits']['retrieval_fit']['end_exclusive']
    half_seconds = SETTINGS['transition_half_life_days']*86400
    pairs = con.execute(f"""SELECT p.item,p.next_item,count(*) AS count,
        sum(pow(0.5,epoch(cast(? AS TIMESTAMP)-s.end_ts)/{half_seconds})) AS decayed
        FROM fit_edges p JOIN sessions s USING(session_id) GROUP BY p.item,p.next_item ORDER BY p.item,p.next_item""",[end]).fetchdf()
    def table(field):
        result = {}
        for item,group in pairs.groupby('item',sort=False):
            ids=np.searchsorted(items,group.next_item.to_numpy())
            ids,score=top_indices(ids,group[field].to_numpy(),SETTINGS['candidate_limit'])
            result[int(np.searchsorted(items,item))]=(ids.astype(np.int32),score.astype(np.float32))
        return result
    transitions,decayed = table('count'),table('decayed')
    print('Computing binary-session cooccurrence, cosine and support shrinkage',flush=True)
    cooccurrence = (matrix.T @ matrix).tocsr()
    cooccurrence.setdiag(0); cooccurrence.eliminate_zeros();cooccurrence.sort_indices()
    cosine = relation_matrix(cooccurrence,support,0)
    shrunk = relation_matrix(cooccurrence,support,SETTINGS['cooccurrence_shrinkage'])
    model = BehavioralModels(items,popularity,clicks,support,matrix,np.array(session_ids),transitions,decayed,cosine,shrunk)
    con.close()
    with artifact.open('wb') as f:
        pickle.dump(model,f,protocol=pickle.HIGHEST_PROTOCOL)
    info = {
        'fitted_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'fit_split':'retrieval_fit','fit_end_exclusive':end,
        'historical_sessions':matrix.shape[0],'training_items':len(items),'unique_session_item_memberships':matrix.nnz,
        'artifact_bytes':artifact.stat().st_size,'artifact_sha256':sha(artifact),
        'dataset_manifest_sha256':sha(REPORT/'dataset.json'),
        'project_config_sha256':sha(PROJECT_PATH),'experiment_config_sha256':sha(SETTINGS_PATH),
        'model_code_sha256':sha(__file__),'fit_seconds':time.perf_counter()-start,
        'final_accessed':False,'aws_spend_usd':0.0,
    }
    write_json(REPORT/'fit.json',info)
    print(json.dumps(info,indent=2),flush=True)


def load():
    info=json.loads((REPORT/'fit.json').read_text())
    artifact=LOCAL/'behavioral-models.pickle'
    for key,path in [('project_config_sha256',PROJECT_PATH),('experiment_config_sha256',SETTINGS_PATH),('model_code_sha256',__file__),('artifact_sha256',artifact),('dataset_manifest_sha256',REPORT/'dataset.json')]:
        if info[key]!=sha(path):
            raise ValueError(f'Frozen fit check failed: {key}')
    with artifact.open('rb') as f:
        return pickle.load(f)
