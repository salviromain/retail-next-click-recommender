"""Separately versioned causal refresh; never opens the original full-data audit DB."""
from collections import OrderedDict
import datetime as dt
import json
import pickle
import time

import numpy as np
import pandas as pd
from scipy import sparse

from .baselines import BehavioralModels, complete_ranking, load as load_frozen, relation_matrix, top_indices
from .data import ROOT, LOCAL as V1_LOCAL, REPORT as V1_REPORT, PROJECT, SETTINGS, SETTINGS_PATH, FinalTestAccessError, connect_snapshot, require_development_split, sha, write_json
from .evaluation import metrics

CONFIG_PATH=ROOT/'config/retrieval-refresh.json'
CONFIG=json.loads(CONFIG_PATH.read_text())
LOCAL=ROOT/'data/processed/recommendation'/CONFIG['run_id']
REPORT=ROOT/'reports/recommendation'/CONFIG['run_id']
METHODS=SETTINGS['models']


def require_split(name):
    require_development_split(name)
    if name not in CONFIG['evaluation_splits']:
        raise FinalTestAccessError('Only the two declared development comparison blocks are available')


def validate_cutoff(value):
    date=dt.date.fromisoformat(value)
    if date>=dt.date.fromisoformat(CONFIG['final_period_start_exclusive']):
        raise FinalTestAccessError('A reserved-period snapshot is forbidden')
    if date<dt.date.fromisoformat(PROJECT['splits']['retrieval_fit']['end_exclusive']):
        raise ValueError('Snapshot precedes the declared minimum fitting period')
    return date.isoformat()


def session_cutoff(start):
    return validate_cutoff(pd.Timestamp(start).date().isoformat())


def reference_hashes():
    return {str(p.relative_to(ROOT)):sha(p) for p in sorted(V1_REPORT.iterdir()) if p.is_file()}


def cohort(con,split):
    require_split(split)
    query=con.execute('SELECT q.*,s.start_ts AS session_start FROM evaluation_queries q JOIN sessions s USING(session_id) WHERE q.split=? ORDER BY q.session_id,q.position',[split]).fetchdf()
    query['snapshot_cutoff']=query.session_start.map(session_cutoff)
    original=con.execute('SELECT * FROM read_parquet(?)',[str(V1_LOCAL/(split+'-predictions.parquet'))]).fetchdf()
    assert len(original)==len(query) and original.query_id.is_unique and query.query_id.is_unique
    checked=query[['query_id','session_id','target_item','prediction_time']].merge(original[['query_id','session_id','target_item','prediction_time']],on='query_id',suffixes=('_query','_saved'),validate='one_to_one')
    for field in ['session_id','target_item','prediction_time']:
        assert checked[field+'_query'].equals(checked[field+'_saved'])
    keep=['query_id','target_in_training','target_in_prefix']+[method+'_rank' for method in METHODS]
    return query.merge(original[keep],on='query_id',validate='one_to_one',sort=False)


def historical_sessions(con,cutoff):
    """Production eligibility, shared by fit and causal-boundary unit tests."""
    cutoff=validate_cutoff(cutoff)
    lower=dt.date.fromisoformat(CONFIG['training_start_inclusive']).isoformat()
    con.execute(f"""CREATE OR REPLACE TEMP VIEW refresh_history AS
        SELECT session_id,start_ts,end_ts FROM sessions
        WHERE start_ts>=TIMESTAMP '{lower}' AND end_ts<TIMESTAMP '{cutoff}'""")


def fit_one(con,cutoff):
    cutoff=validate_cutoff(cutoff)
    started=time.perf_counter()
    historical_sessions(con,cutoff)
    bounds=con.execute('SELECT count(*),min(start_ts),max(end_ts) FROM refresh_history').fetchone()
    assert bounds[0]>0 and pd.Timestamp(bounds[2])<pd.Timestamp(cutoff)
    population=con.execute('SELECT e.item,count(*) AS clicks FROM events e JOIN refresh_history h USING(session_id) GROUP BY e.item ORDER BY e.item').fetchdf()
    items=population.item.to_numpy(dtype=np.int64);clicks=population.clicks.to_numpy()
    popularity=items[np.lexsort((items,-clicks))]
    cursor=con.execute('SELECT e.session_id,list(DISTINCT e.item ORDER BY e.item) AS items FROM events e JOIN refresh_history h USING(session_id) GROUP BY e.session_id,h.end_ts ORDER BY h.end_ts,e.session_id')
    lengths=[];columns=[];sessions=[]
    while rows:=cursor.fetchmany(100000):
        lengths.extend(len(row[1]) for row in rows)
        sessions.extend(row[0] for row in rows)
        columns.append(np.searchsorted(items,np.array([i for row in rows for i in row[1]],dtype=np.int64)).astype(np.int32))
    ids=np.concatenate(columns)
    matrix=sparse.csr_matrix((np.ones(len(ids),dtype=np.float32),ids,np.r_[0,np.cumsum(lengths)]),shape=(len(lengths),len(items)))
    matrix.sort_indices()
    support=np.asarray(matrix.sum(axis=0)).ravel().astype(np.float64)
    # Construct immediate pairs only inside eligible completed sessions. Do not use
    # v1 fit_edges, which intentionally excludes later historical sessions.
    half=SETTINGS['transition_half_life_days']*86400
    pairs=con.execute(f"""WITH blocks AS (
        SELECT e.session_id,e.item,e.ts,e.event_idx,h.end_ts,
               count(*) OVER (PARTITION BY e.session_id,e.ts) AS block_size
        FROM events e JOIN refresh_history h USING(session_id)), adjacent AS (
        SELECT *,lead(item) OVER w AS next_item,lead(ts) OVER w AS next_ts,
               lead(block_size) OVER w AS next_block_size
        FROM blocks WINDOW w AS (PARTITION BY session_id ORDER BY ts,event_idx))
        SELECT item,next_item,count(*) AS count,
            sum(pow(0.5,epoch(TIMESTAMP '{cutoff}'-end_ts)/{half})) AS decayed
        FROM adjacent WHERE next_ts>ts AND block_size=1 AND next_block_size=1
        GROUP BY item,next_item ORDER BY item,next_item""").fetchdf()
    def table(field):
        result={}
        for item,group in pairs.groupby('item',sort=False):
            ids=np.searchsorted(items,group.next_item.to_numpy())
            ids,score=top_indices(ids,group[field].to_numpy(),SETTINGS['candidate_limit'])
            result[int(np.searchsorted(items,item))]=(ids.astype(np.int32),score.astype(np.float32))
        return result
    transition,decayed=table('count'),table('decayed')
    co=(matrix.T@matrix).tocsr();co.setdiag(0);co.eliminate_zeros();co.sort_indices()
    cosine=relation_matrix(co,support,0)
    shrunk=relation_matrix(co,support,SETTINGS['cooccurrence_shrinkage'])
    model=BehavioralModels(items,popularity,clicks,support,matrix,np.asarray(sessions),transition,decayed,cosine,shrunk)
    info={'cutoff_exclusive':cutoff,'historical_sessions':len(sessions),'historical_items':len(items),
          'first_historical_start':bounds[1],'maximum_historical_end':bounds[2],
          'binary_memberships':matrix.nnz,'fit_seconds':time.perf_counter()-started}
    return model,info


def fit():
    for name in CONFIG['evaluation_splits']:
        require_split(name)
    if (REPORT/'fit.json').exists():
        raise FileExistsError('Refresh run already fitted; preserve it')
    LOCAL.mkdir(parents=True,exist_ok=True);REPORT.mkdir(parents=True,exist_ok=True)
    snapshots=LOCAL/'snapshots';snapshots.mkdir(exist_ok=True)
    initial=reference_hashes()
    source=V1_LOCAL/'development.duckdb'
    source_hash=sha(source)
    assert source_hash==json.loads((V1_REPORT/'dataset.json').read_text())['development_database_sha256']
    con=connect_snapshot('validation')
    sampled=pd.concat([cohort(con,s) for s in CONFIG['evaluation_splits']],ignore_index=True)
    records=[]
    for cutoff in sorted(sampled.snapshot_cutoff.unique()):
        print(f'Fit causal daily snapshot {cutoff}',flush=True)
        path=snapshots/(cutoff+'.pickle')
        if path.exists():
            raise FileExistsError(f'Unfinished snapshot already exists: {path}; do not silently replace it')
        model,info=fit_one(con,cutoff)
        active=sampled.loc[sampled.snapshot_cutoff.eq(cutoff)]
        assert active.session_start.min()>=pd.Timestamp(cutoff)
        overlap=len(set(active.session_id)&set(model.session_ids.tolist()))
        assert overlap==0
        with path.open('wb') as f:
            pickle.dump(model,f,protocol=pickle.HIGHEST_PROTOCOL)
        info.update({'assigned_evaluation_sessions':int(active.session_id.nunique()),
                     'minimum_assigned_session_start':active.session_start.min(),
                     'assigned_session_overlap':overlap,'artifact_sha256':sha(path),
                     'artifact_bytes':path.stat().st_size})
        records.append(info)
        print(json.dumps(info,default=str),flush=True)
        del model
    con.close()
    assert source_hash==sha(source)
    assert initial==reference_hashes()
    write_json(REPORT/'fit.json',{
        'fitted_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'snapshots':records,
        'refresh_config_sha256':sha(CONFIG_PATH),'reference_settings_sha256':sha(SETTINGS_PATH),
        'refresh_code_sha256':sha(__file__),'baseline_code_sha256':sha(ROOT/'src/retail_recommender/baselines.py'),
        'source_database_sha256_before':source_hash,'source_database_sha256_after':source_hash,
        'reference_report_hashes':initial,'frozen_artifact_sha256':sha(V1_LOCAL/'behavioral-models.pickle'),
        'final_accessed':False,'aws_spend_usd':0.0})


def load_snapshot(info):
    path=LOCAL/'snapshots'/(info['cutoff_exclusive']+'.pickle')
    if sha(path)!=info['artifact_sha256']:
        raise ValueError('Refresh artifact hash mismatch')
    with path.open('rb') as f:
        return pickle.load(f)


def popularity_ablation(frozen_native,popularity):
    """Change only popularity/native catalog source; retain old behavioral lists."""
    native=dict(frozen_native)
    native['popularity']={int(item):1.0/(rank+1) for rank,item in enumerate(popularity[:SETTINGS['candidate_limit']])}
    fused={}
    for name,weight in SETTINGS['fusion']['sources'].items():
        for rank,item in enumerate(native[name],1):
            fused[item]=fused.get(item,0)+weight/(SETTINGS['fusion']['rrf_constant']+rank)
    ids,scores=top_indices(list(fused),list(fused.values()),SETTINGS['candidate_limit'])
    native['fusion']=dict(zip(ids.tolist(),scores.tolist()))
    return {name:complete_ranking(native[name],popularity,SETTINGS['candidate_limit']) for name in METHODS}


def paired_coverage(frame,fresh,old):
    codes,ids=pd.factorize(frame.session_id,sort=True)
    counts=np.bincount(codes)
    delta=np.bincount(codes,weights=(fresh>0).astype(float)-(old>0).astype(float))
    rng=np.random.default_rng(CONFIG['bootstrap']['seed'])
    click=[];macro=[]
    for _ in range(CONFIG['bootstrap']['replicates']//20):
        pick=rng.integers(len(ids),size=(20,len(ids)))
        click.extend((delta[pick].sum(axis=1)/counts[pick].sum(axis=1)).tolist())
        macro.extend((delta[pick]/counts[pick]).mean(axis=1).tolist())
    return {'click_recall200_difference':float(delta.sum()/counts.sum()),
            'click_percentile_95_interval':np.quantile(click,[.025,.975]).tolist(),
            'mean_session_recall200_difference':float(np.mean(delta/counts)),
            'mean_session_percentile_95_interval':np.quantile(macro,[.025,.975]).tolist(),
            'replicates':len(click),'unit':'Paired sessions; click metric is ratio of resampled total hits to total queries',
            'caution':CONFIG['bootstrap']['caution']}


def evaluate(split=None):
    names=[split] if split else CONFIG['evaluation_splits']
    for name in names:
        require_split(name)
        if (REPORT/(name+'.json')).exists():
            raise FileExistsError('Refresh comparison already scored; preserve this run')
    fitted=json.loads((REPORT/'fit.json').read_text())
    assert fitted['refresh_config_sha256']==sha(CONFIG_PATH)
    assert fitted['reference_settings_sha256']==sha(SETTINGS_PATH)
    assert fitted['refresh_code_sha256']==sha(__file__)
    assert fitted['baseline_code_sha256']==sha(ROOT/'src/retail_recommender/baselines.py')
    assert fitted['reference_report_hashes']==reference_hashes()
    assert fitted['frozen_artifact_sha256']==sha(V1_LOCAL/'behavioral-models.pickle')
    frozen=load_frozen()
    snapshot_by_date={x['cutoff_exclusive']:x for x in fitted['snapshots']}
    for name in names:
        con=connect_snapshot(name)
        query=cohort(con,name)
        con.close()
        ranks={policy:{method:np.zeros(len(query),dtype=np.int16) for method in METHODS} for policy in CONFIG['policies']}
        for method in METHODS:
            ranks['frozen_v1'][method]=query[method+'_rank'].to_numpy(dtype=np.int16)
        history_seen=np.zeros(len(query),dtype=bool)
        training_frequency=np.zeros(len(query),dtype=np.int64)
        started=time.perf_counter();timings=[]
        print(f'Compare refresh on {name}: {len(query):,} exact v1 queries / {query.session_id.nunique():,} sessions',flush=True)
        for cutoff,indexes in query.groupby('snapshot_cutoff',sort=True).indices.items():
            model=load_snapshot(snapshot_by_date[cutoff])
            old_cache=OrderedDict();new_cache=OrderedDict()
            group_start=time.perf_counter()
            active=query.iloc[indexes]
            assert active.session_start.min()>=pd.Timestamp(cutoff)
            assert not set(active.session_id)&set(model.session_ids.tolist())
            for index,row in zip(indexes,active.itertuples(index=False)):
                prefix=[int(x) for x in row.prefix_items]
                key=tuple(prefix[-SETTINGS['prefix_context_limit']:])
                tick=time.perf_counter()
                if key in old_cache:
                    old_native=old_cache.pop(key);old_cache[key]=old_native
                else:
                    old_native=frozen.all_native(prefix);old_cache[key]=old_native
                    if len(old_cache)>256:
                        old_cache.popitem(last=False)
                ablation=popularity_ablation(old_native,model.popularity)
                if key in new_cache:
                    fresh=new_cache.pop(key);new_cache[key]=fresh
                else:
                    fresh=model.rank_all(prefix)[0];new_cache[key]=fresh
                    if len(new_cache)>256:
                        new_cache.popitem(last=False)
                timings.append((time.perf_counter()-tick)*1000)
                # Targets are examined only after all prediction lists exist.
                target=int(row.target_item)
                for policy,ranking in [('popularity_catalog_refresh',ablation),('full_daily_refresh',fresh)]:
                    for method,items in ranking.items():
                        try:
                            ranks[policy][method][index]=items.index(target)+1
                        except ValueError:
                            pass
                ti=model.item_index.get(target)
                history_seen[index]=ti is not None
                training_frequency[index]=int(model.counts[ti]) if ti is not None else 0
            print(f'{name} snapshot {cutoff}: {len(active):,} queries, {time.perf_counter()-group_start:.1f}s',flush=True)
            del model
        query['refreshed_history_seen_target']=history_seen
        query['refreshed_target_training_clicks']=training_frequency
        old_known=query.target_in_training.to_numpy(dtype=bool)
        prefix_known=query.target_in_prefix.to_numpy(dtype=bool)
        different=query.target_item.to_numpy()!=query.prefix_items.map(lambda x:int(x[-1])).to_numpy()
        dates=pd.to_datetime(query.prediction_time).dt.strftime('%Y-%m-%d')
        categories={'newly_seen_in_completed_history':~old_known&history_seen,
                    'known_in_frozen_history':old_known,
                    'absent_even_from_refreshed_history':~history_seen,
                    'different_next_item':different,'repeat_current_item':~different}
        output={}
        for policy,methods in ranks.items():
            output[policy]={}
            for method,values in methods.items():
                result=metrics(query,values)
                codes,ids=pd.factorize(query.session_id,sort=True)
                result['mean_session_candidate_recall_at_200']=float(np.mean(np.bincount(codes,weights=values>0)/np.bincount(codes)))
                output[policy][method]={'overall':result,
                    'slices':{label:metrics(query,values,mask) for label,mask in categories.items()},
                    'daily':{day:metrics(query,values,dates.eq(day).to_numpy()) for day in sorted(dates.unique())}}
                query[policy+'__'+method+'_rank']=values
        original=ranks['frozen_v1']['fusion'];updated=ranks['full_daily_refresh']['fusion']
        recovered=(original==0)&(updated>0);lost=(original>0)&(updated==0)
        paired={policy:paired_coverage(query,values['fusion'],original) for policy,values in ranks.items() if policy!='frozen_v1'}
        categories_exclusive={'newly_seen_in_completed_history':~old_known&history_seen,
                              'known_in_frozen_history':old_known,
                              'prefix_only_or_unseen_after_refresh':~old_known&~history_seen}
        decomposition={label:{'queries':int(mask.sum()),'recovered_targets':int((recovered&mask).sum()),'lost_targets':int((lost&mask).sum())} for label,mask in categories_exclusive.items()}
        assert sum(x['recovered_targets'] for x in decomposition.values())==recovered.sum()
        result={
            'evaluated_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':name,
            'queries':len(query),'sessions':int(query.session_id.nunique()),'policies':output,
            'primary_method':'fusion','paired_fusion_coverage_gain':paired,
            'recovered_targets':int(recovered.sum()),'lost_targets':int(lost.sum()),
            'coverage_gain_decomposition':decomposition,
            'catalog':{'frozen_history_seen_target_fraction':float(old_known.mean()),
                       'refreshed_history_seen_target_fraction':float(history_seen.mean()),
                       'frozen_history_or_observed_prefix_fraction':float((old_known|prefix_known).mean()),
                       'refreshed_history_or_observed_prefix_fraction':float((history_seen|prefix_known).mean())},
            'runtime':{'total_seconds':time.perf_counter()-started,
                       'cached_joint_refresh_comparison_query_ms_p50':float(np.quantile(timings,.5)),
                       'cached_joint_refresh_comparison_query_ms_p95':float(np.quantile(timings,.95)),
                       'note':'Both ablation and full refresh jointly; prefix caches up to 256, excludes snapshot load/fit. Not an uncached serving latency benchmark.'},
            'fit_manifest_sha256':sha(REPORT/'fit.json'),'refresh_config_sha256':sha(CONFIG_PATH),
            'refresh_code_sha256':sha(__file__),'reference_report_hashes':reference_hashes(),
            'cohort':'Identical v1 saved evaluation queries; no resampling, eligibility changes or target filtering',
            'final_accessed':False,'learned_ranker_trained':False,'aws_spend_usd':0.0,
        }
        path=LOCAL/(name+'-predictions.parquet')
        con=connect_snapshot(name)
        con.register('refresh_predictions',query.drop(columns=['prefix_items']))
        escaped=str(path).replace("'","''")
        con.execute(f"COPY refresh_predictions TO '{escaped}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        con.close()
        result['predictions_sha256']=sha(path)
        write_json(REPORT/(name+'.json'),result)
        print(json.dumps({'split':name,'fusion':{p:output[p]['fusion']['overall'] for p in CONFIG['policies']},'catalog':result['catalog'],'paired_coverage':paired},indent=2),flush=True)
    assert fitted['reference_report_hashes']==reference_hashes()
    assert fitted['source_database_sha256_before']==sha(V1_LOCAL/'development.duckdb')
