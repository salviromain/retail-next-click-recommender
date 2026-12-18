"""Prospectively frozen replica of v2 fitting, with separate final authorization."""
import json
import pickle
import time

import numpy as np
import pandas as pd
from scipy import sparse

from . import final_release as release
from .baselines import BehavioralModels, relation_matrix, top_indices
from .data import ROOT, SETTINGS, sha, write_json


def historical_sessions(con, cutoff):
    if cutoff not in release.CONFIG['snapshot_cutoffs'] + ['2014-09-23']:
        raise ValueError('Cutoff is outside the frozen schedule or development preflight')
    lower = release.CONFIG['history_start_inclusive']
    con.execute(f'''CREATE OR REPLACE TEMP VIEW final_history AS SELECT session_id,start_ts,end_ts FROM sessions
        WHERE start_ts>=TIMESTAMP '{lower}' AND end_ts<TIMESTAMP '{cutoff}' ''')


def fit_snapshot(con, cutoff):
    started = time.perf_counter()
    historical_sessions(con, cutoff)
    bounds = con.execute('SELECT count(*),min(start_ts),max(end_ts) FROM final_history').fetchall()[0]
    assert bounds[0] > 0 and pd.Timestamp(bounds[2]) < pd.Timestamp(cutoff)
    population = con.execute('''SELECT e.item,count(*) AS clicks FROM events e JOIN final_history h USING(session_id)
        GROUP BY e.item ORDER BY e.item''').fetchdf()
    items = population.item.to_numpy(dtype=np.int64); clicks = population.clicks.to_numpy()
    popularity = items[np.lexsort((items, -clicks))]
    cursor = con.execute('''SELECT e.session_id,list(DISTINCT e.item ORDER BY e.item) AS items
        FROM events e JOIN final_history h USING(session_id) GROUP BY e.session_id,h.end_ts ORDER BY h.end_ts,e.session_id''')
    lengths, columns, sessions = [], [], []
    while rows := cursor.fetchmany(100000):
        lengths.extend(len(row[1]) for row in rows); sessions.extend(row[0] for row in rows)
        columns.append(np.searchsorted(items, np.array([i for row in rows for i in row[1]], dtype=np.int64)).astype(np.int32))
    ids = np.concatenate(columns)
    matrix = sparse.csr_matrix((np.ones(len(ids), dtype=np.float32), ids, np.r_[0, np.cumsum(lengths)]),
                               shape=(len(lengths), len(items)))
    matrix.sort_indices()
    support = np.asarray(matrix.sum(axis=0)).ravel().astype(np.float64)
    half = SETTINGS['transition_half_life_days'] * 86400
    pairs = con.execute(f'''WITH blocks AS (
        SELECT e.session_id,e.item,e.ts,e.event_idx,h.end_ts,
               count(*) OVER (PARTITION BY e.session_id,e.ts) AS block_size
        FROM events e JOIN final_history h USING(session_id)), adjacent AS (
        SELECT *,lead(item) OVER w AS next_item,lead(ts) OVER w AS next_ts,
               lead(block_size) OVER w AS next_block_size
        FROM blocks WINDOW w AS (PARTITION BY session_id ORDER BY ts,event_idx))
        SELECT item,next_item,count(*) AS count,
            sum(pow(0.5,epoch(TIMESTAMP '{cutoff}'-end_ts)/{half})) AS decayed
        FROM adjacent WHERE next_ts>ts AND block_size=1 AND next_block_size=1
        GROUP BY item,next_item ORDER BY item,next_item''').fetchdf()
    def table(field):
        result = {}
        for item, group in pairs.groupby('item', sort=False):
            indexes = np.searchsorted(items, group.next_item.to_numpy())
            indexes, score = top_indices(indexes, group[field].to_numpy(), SETTINGS['candidate_limit'])
            result[int(np.searchsorted(items, item))] = (indexes.astype(np.int32), score.astype(np.float32))
        return result
    transition, decayed = table('count'), table('decayed')
    co = (matrix.T @ matrix).tocsr(); co.setdiag(0); co.eliminate_zeros(); co.sort_indices()
    cosine = relation_matrix(co, support, 0)
    shrunk = relation_matrix(co, support, SETTINGS['cooccurrence_shrinkage'])
    model = BehavioralModels(items, popularity, clicks, support, matrix, np.asarray(sessions), transition, decayed, cosine, shrunk)
    info = {'cutoff_exclusive': cutoff, 'historical_sessions': len(sessions), 'historical_items': len(items),
            'first_historical_start': bounds[1], 'maximum_historical_end': bounds[2],
            'binary_memberships': matrix.nnz, 'fit_seconds': time.perf_counter()-started}
    return model, info


def fit_final(resume=False):
    if (release.REPORT / 'snapshots.json').exists():
        raise FileExistsError('Final snapshots already sealed; never refit')
    release.stage_start('snapshot-fitting-started', resume)
    release.committed(release.REPORT / 'dataset.json')
    from .final_data import connect_final
    con = connect_final()
    assigned = con.execute('SELECT session_id,snapshot_cutoff,min(session_start) AS start FROM selected_queries GROUP BY ALL').fetchdf()
    folder = release.LOCAL / 'snapshots'; folder.mkdir(exist_ok=True)
    records = []; catalog = set()
    for cutoff in release.CONFIG['snapshot_cutoffs']:
        artifact = folder / (cutoff + '.pickle')
        receipt = release.REPORT / 'snapshots' / (cutoff + '.json')
        if receipt.exists():
            if not resume:
                raise FileExistsError('Partial snapshot run requires explicit resume')
            info = json.loads(receipt.read_text())
            assert info['freeze_sha256'] == sha(release.REPORT / 'freeze.json') and info['artifact_sha256'] == sha(artifact)
            with artifact.open('rb') as handle:
                model = pickle.load(handle)
        else:
            if artifact.exists():
                raise FileExistsError('Unsealed snapshot artifact exists')
            print('Fit final causal snapshot ' + cutoff, flush=True)
            model, info = fit_snapshot(con, cutoff)
            active = assigned.loc[assigned.snapshot_cutoff.eq(cutoff)]
            overlap = len(set(active.session_id) & set(model.session_ids.tolist()))
            assert overlap == 0 and (active.empty or active.start.min() >= pd.Timestamp(cutoff))
            with artifact.open('wb') as handle:
                pickle.dump(model, handle, protocol=pickle.HIGHEST_PROTOCOL)
            info.update(artifact_sha256=sha(artifact), artifact_bytes=artifact.stat().st_size,
                        own_session_overlap=overlap, minimum_assigned_start=None if active.empty else active.start.min(),
                        freeze_sha256=sha(release.REPORT / 'freeze.json'))
            write_json(receipt, info)
        records.append(info); catalog.update(model.items.tolist()); del model
        print(json.dumps({'cutoff': cutoff, 'historical_sessions': info['historical_sessions'],
                          'fit_seconds': info['fit_seconds']}), flush=True)
    prefixes = con.execute('SELECT DISTINCT unnest(prefix_items) AS item FROM selected_queries').fetchnumpy()['item']
    catalog.update(prefixes.tolist())
    con.close()
    np.save(release.LOCAL / 'available-catalog.npy', np.array(sorted(catalog), dtype=np.int64))
    write_json(release.REPORT / 'snapshots.json', {'sealed_at_utc': release.now(), 'snapshots': records,
               'catalog_size': len(catalog), 'catalog_sha256': sha(release.LOCAL / 'available-catalog.npy'),
               'freeze_sha256': sha(release.REPORT / 'freeze.json'), 'dataset_sha256': sha(release.REPORT / 'dataset.json'),
               'fit_start_ledger_sha256': sha(release.REPORT / 'snapshot-fitting-started.json'),
               'final_accessed': True, 'ranker_refitted': False, 'final_scored': False, 'aws_spend_usd': 0.0})
