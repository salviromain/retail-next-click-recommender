"""Six fixed learners, training-only scaling and selection before stress scoring."""
import datetime as dt
import json
import pickle
import time

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
import lightgbm as lgb

from .data import ROOT, sha, sql_path, write_json
from .evaluation import metrics, paired_interval
from .reranking_data import CONFIG, CONFIG_PATH, LOCAL, REPORT, FEATURES, require_split, reference_seals
from . import refresh


def transform_features(values):
    """Deterministic transforms; no labels, fitted statistics or identities."""
    x=np.asarray(values,dtype=np.float32).copy()
    if x.ndim!=2 or x.shape[1]!=len(FEATURES):
        raise ValueError('Unexpected feature matrix shape')
    for column,field in enumerate(FEATURES):
        v=x[:,column]
        if field=='prefix_distance':
            x[:,column]=np.where(v>=0,1.0/(np.maximum(v,0)+1),0)
        elif field.endswith('_rank'):
            x[:,column]=np.where(v>0,1.0/np.maximum(v,1),0)
        elif field not in ['candidate_in_prefix','candidate_is_last']:
            x[:,column]=np.log1p(np.maximum(v,0))
    if not np.isfinite(x).all():
        raise ValueError('Nonfinite transformed feature')
    return x


def target_ranks(scores,target_positions,width=200):
    """Score ties preserve original pool order; misses never become successes."""
    scores=np.asarray(scores).reshape(-1,width)
    position=np.asarray(target_positions,dtype=int)
    if len(scores)!=len(position) or np.any((position<0)|(position>width)):
        raise ValueError('Ranking group shape or target position mismatch')
    if not np.isfinite(scores).all():
        raise ValueError('Nonfinite model score')
    target=scores[np.arange(len(scores)),np.maximum(position-1,0)]
    better=(scores>target[:,None]).sum(axis=1)
    tied_before=((scores==target[:,None])&(np.arange(1,width+1)[None,:]<position[:,None])).sum(axis=1)
    return np.where(position>0,better+tied_before+1,0).astype(np.int16)


def verify_export(split):
    require_split(split)
    manifest=json.loads((REPORT/(split+'-features.json')).read_text())
    assert manifest['config_sha256']==sha(CONFIG_PATH)
    assert manifest['data_code_sha256']==sha(ROOT/'src/retail_recommender/reranking_data.py')
    assert manifest['reference_report_hashes']==reference_seals()
    for part in manifest['parts']:
        assert sha(LOCAL/'features'/split/part['name'])==part['sha256']
    assert sha(LOCAL/(split+'-queries.parquet'))==manifest['query_metadata_sha256']
    checked=REPORT/(split+'-features-verified.json')
    if not checked.exists():
        raise ValueError('Independent feature verification is required before modeling')
    assert json.loads(checked.read_text())['feature_manifest_sha256']==sha(REPORT/(split+'-features.json'))
    return manifest


def prepare_matrix(split):
    require_split(split)
    manifest=verify_export(split)
    folder=LOCAL/'matrices'/split
    if (folder/'matrix.json').exists():
        info=json.loads((folder/'matrix.json').read_text())
        assert info['export_manifest_sha256']==sha(REPORT/(split+'-features.json'))
        assert info['model_code_sha256']==sha(__file__)
        return folder,info
    folder.mkdir(parents=True,exist_ok=True)
    con=duckdb.connect();con.execute('SET threads=2');con.execute("SET memory_limit='2GB'")
    con.execute('SET temp_directory=?',[str(LOCAL/'matrix-spill')])
    diagnostic=LOCAL/(split+'-queries.parquet')
    all_candidates=LOCAL/'features'/split/'*.parquet'
    where='WHERE target_retrieved' if split=='ranker_train' else ''
    queries=con.execute(f'SELECT * FROM read_parquet({sql_path(diagnostic)}) {where} ORDER BY query_id').fetchdf()
    n=len(queries);width=CONFIG['candidate_limit'];rows=n*width
    if not n:
        raise ValueError('No optimization/evaluation queries')
    x=np.lib.format.open_memmap(folder/'features.npy',mode='w+',dtype=np.float32,shape=(rows,len(FEATURES)))
    y=np.lib.format.open_memmap(folder/'labels.npy',mode='w+',dtype=np.int8,shape=(rows,))
    weight=np.lib.format.open_memmap(folder/'query_weights.npy',mode='w+',dtype=np.float32,shape=(rows,))
    fields=','.join('c.'+field for field in FEATURES)
    condition='WHERE d.target_retrieved' if split=='ranker_train' else ''
    cursor=con.execute(f'''SELECT {fields},c.label,c.session_query_weight,c.query_id
        FROM read_parquet({sql_path(all_candidates)}) c JOIN read_parquet({sql_path(diagnostic)}) d USING(query_id)
        {condition} ORDER BY c.query_id,c.fusion_rank''')
    offset=0
    while True:
        chunk=cursor.fetch_df_chunk(32)
        if not len(chunk):
            break
        count=len(chunk)
        expected=queries.query_id.to_numpy()[np.arange(offset,offset+count)//width]
        assert np.array_equal(chunk.query_id.to_numpy(),expected), 'Ranking group order mismatch'
        assert np.array_equal(chunk.fusion_rank.to_numpy(),np.arange(offset,offset+count)%width+1)
        values=chunk[FEATURES].to_numpy(dtype=np.float32)
        x[offset:offset+count]=transform_features(values)
        y[offset:offset+count]=chunk.label.to_numpy(dtype=np.int8)
        weight[offset:offset+count]=chunk.session_query_weight.to_numpy(dtype=np.float32)
        offset+=count
    assert offset==rows
    x.flush();y.flush();weight.flush()
    labels=np.asarray(y).reshape(n,width)
    positions=queries.fusion_rank.to_numpy(dtype=int)
    assert np.array_equal(labels.sum(axis=1),(positions>0).astype(int))
    if np.any(positions>0):
        assert np.all(labels[np.flatnonzero(positions>0),positions[positions>0]-1]==1)
    del x,y,weight
    path=folder/'queries.parquet'
    con.register('ordered_queries',queries)
    con.execute(f'COPY ordered_queries TO {sql_path(path)} (FORMAT PARQUET, COMPRESSION ZSTD)')
    con.close()
    info={'split':split,'queries':n,'candidate_rows':rows,'width':width,'input_features':FEATURES,
          'export_manifest_sha256':sha(REPORT/(split+'-features.json')),'model_code_sha256':sha(__file__),
          'optimization_miss_groups_omitted':split=='ranker_train',
          'matrix_files':{p.name:sha(p) for p in folder.iterdir() if p.is_file()},
          'final_accessed':False,'aws_spend_usd':0.0}
    write_json(folder/'matrix.json',info)
    print(f'Materialized {split}: {n:,} queries / {rows:,} rows as disk-backed float32 features',flush=True)
    return folder,info


def scale_statistics(x):
    total=np.zeros(x.shape[1],dtype=np.float64);squares=total.copy()
    for start in range(0,len(x),100000):
        part=np.asarray(x[start:start+100000],dtype=np.float64)
        total+=part.sum(axis=0);squares+=(part*part).sum(axis=0)
    mean=total/len(x)
    scale=np.sqrt(np.maximum(squares/len(x)-mean*mean,1e-12))
    return mean.astype(np.float32),scale.astype(np.float32)


def fit():
    if (REPORT/'models.json').exists():
        raise FileExistsError('Learners already fitted; preserve the declared run')
    manifest=verify_export('ranker_train')
    folder,info=prepare_matrix('ranker_train')
    raw=np.load(folder/'features.npy',mmap_mode='r')
    y=np.load(folder/'labels.npy',mmap_mode='r')
    weights=np.array(np.load(folder/'query_weights.npy',mmap_mode='r'),dtype=np.float64)
    weights/=weights.mean()
    mean,scale=scale_statistics(raw)
    scaled=np.lib.format.open_memmap(folder/'scaled.npy',mode='w+',dtype=np.float32,shape=raw.shape)
    for start in range(0,len(raw),100000):
        scaled[start:start+100000]=(raw[start:start+100000]-mean)/scale
    scaled.flush()
    groups=np.full(info['queries'],info['width'],dtype=np.int32)
    assert groups.sum()==len(y) and np.all(np.asarray(y).reshape(-1,info['width']).sum(axis=1)==1)
    model_dir=LOCAL/'models';model_dir.mkdir(exist_ok=True)
    records=[]
    for spec in CONFIG['models']:
        path=model_dir/(spec['name']+'.pickle')
        if path.exists():
            raise FileExistsError('An unfinished model artifact exists; do not silently replace it')
        started=time.perf_counter()
        print(f"Fit {spec['name']} on {info['queries']:,} retrieved-target groups / {len(y):,} candidates",flush=True)
        with threadpool_limits(limits=CONFIG['cpu_threads_per_fit']):
            if spec['kind']=='logistic':
                model=LogisticRegression(alpha=1/spec['C'],random_state=CONFIG['seed'],**CONFIG['logistic'])
                pointwise=weights/info['width']
                pointwise/=pointwise.mean()
                model.fit(scaled,y,sample_weight=pointwise)
                converged=bool(np.max(model.n_iter_)<CONFIG['logistic']['max_iter'])
                iterations=model.n_iter_.tolist()
            else:
                parameters=dict(CONFIG['lightgbm'],n_jobs=CONFIG['cpu_threads_per_fit'],random_state=CONFIG['seed'],
                                num_leaves=spec['num_leaves'],n_estimators=spec['n_estimators'])
                model=lgb.LGBMRanker(**parameters)
                model.fit(scaled,y,group=groups,sample_weight=weights,feature_name=FEATURES)
                converged=True;iterations=int(model.n_estimators_)
        with path.open('wb') as f:
            pickle.dump({'spec':spec,'model':model,'mean':mean,'scale':scale,'features':FEATURES},f,protocol=pickle.HIGHEST_PROTOCOL)
        record={'spec':spec,'artifact_sha256':sha(path),'artifact_bytes':path.stat().st_size,
                'fit_seconds':time.perf_counter()-started,'solver_converged':converged,'iterations':iterations}
        records.append(record);print(json.dumps(record),flush=True)
        del model
    result={'fitted_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'models':records,
            'optimization_queries':info['queries'],'optimization_rows':len(y),
            'training_export_queries':manifest['queries'],'omitted_miss_groups':manifest['queries_without_target'],
            'feature_names':FEATURES,'scaler_fit_split':'ranker_train optimization rows only',
            'matrix_manifest_sha256':sha(folder/'matrix.json'),'training_export_manifest_sha256':sha(REPORT/'ranker_train-features.json'),
            'config_sha256':sha(CONFIG_PATH),'model_code_sha256':sha(__file__),'reference_report_hashes':reference_seals(),
            'runtime':{'lightgbm':lgb.__version__},'final_accessed':False,'aws_spend_usd':0.0}
    write_json(REPORT/'models.json',result)


def load_models(selected=None):
    info=json.loads((REPORT/'models.json').read_text())
    assert info['config_sha256']==sha(CONFIG_PATH)
    assert info['model_code_sha256']==sha(__file__)
    assert info['reference_report_hashes']==reference_seals()
    records=info['models'] if selected is None else [r for r in info['models'] if r['spec']['name']==selected]
    if not records:
        raise ValueError('Selected learner not in fitted manifest')
    for record in records:
        path=LOCAL/'models'/(record['spec']['name']+'.pickle')
        assert sha(path)==record['artifact_sha256']
        with path.open('rb') as f:
            bundle=pickle.load(f)
        assert bundle['features']==FEATURES
        yield record,bundle


def model_target_ranks(bundle,x,positions):
    ranks=[];width=CONFIG['candidate_limit'];queries_per_batch=500
    model=bundle['model']
    for begin in range(0,len(positions),queries_per_batch):
        end=min(begin+queries_per_batch,len(positions))
        part=(np.asarray(x[begin*width:end*width])-bundle['mean'])/bundle['scale']
        with threadpool_limits(limits=CONFIG['cpu_threads_per_fit']):
            if bundle['spec']['kind']=='logistic':
                scores=model.decision_function(part)
            else:
                scores=model.booster_.predict(part,num_threads=CONFIG['cpu_threads_per_fit'])
        ranks.append(target_ranks(scores,positions[begin:end],width))
    return np.concatenate(ranks)


def summarize(frame,rank):
    different=frame.target_item.to_numpy()!=frame.last_item.to_numpy()
    masks={'different_next_item':different,'repeat_current_item':~different,
           'unseen_in_snapshot':~frame.target_in_history.to_numpy(dtype=bool),
           'prefix_length_1':frame.position.to_numpy()==1,
           'prefix_length_2_5':frame.position.between(2,5).to_numpy(),
           'prefix_length_over_5':frame.position.to_numpy()>5}
    days=pd.to_datetime(frame.prediction_time).dt.strftime('%Y-%m-%d')
    return {'overall':metrics(frame,rank),'slices':{k:metrics(frame,rank,m) for k,m in masks.items()},
            'daily':{d:metrics(frame,rank,days.eq(d).to_numpy()) for d in sorted(days.unique())}}


def comparisons(frame,rank,reference_name):
    result={}
    for label,name in [('same_pool_fusion','fusion'),('strongest_refreshed_reference',reference_name)]:
        original=frame[name+'_rank'].to_numpy(dtype=np.int16)
        result[label]={'reference_method':name,'paired_hit10':paired_interval(frame,rank,original)}
    return result


def selection_key(scores):
    return scores['overall']['mean_session_hit_at_10'],scores['overall']['mean_session_mrr_at_10']


def validate():
    if (REPORT/'selection.json').exists() or (REPORT/'validation.json').exists():
        raise FileExistsError('Validation already opened and selected; do not retune')
    folder,info=prepare_matrix('validation')
    con=duckdb.connect()
    frame=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',[str(folder/'queries.parquet')]).fetchdf()
    con.close()
    x=np.load(folder/'features.npy',mmap_mode='r')
    positions=frame.fusion_rank.to_numpy(dtype=int)
    reference_scores={name:summarize(frame,frame[name+'_rank'].to_numpy()) for name in refresh.METHODS}
    reference=max(refresh.METHODS,key=lambda n:(*selection_key(reference_scores[n]),-refresh.METHODS.index(n)))
    scores={};timings={};saved=frame.copy()
    for record,bundle in load_models():
        name=record['spec']['name'];started=time.perf_counter()
        print(f'Validation score {name}',flush=True)
        rank=model_target_ranks(bundle,x,positions)
        assert np.array_equal(rank>0,positions>0)
        scores[name]=summarize(frame,rank);saved[name+'_rank']=rank
        timings[name]=time.perf_counter()-started
        print(json.dumps({'model':name,**scores[name]['overall'],'seconds':timings[name]}),flush=True)
    names=[r['name'] for r in CONFIG['models']]
    winner=max(names,key=lambda n:(*selection_key(scores[n]),-names.index(n)))
    con=duckdb.connect();con.register('predictions',saved)
    path=LOCAL/'validation-predictions.parquet'
    con.execute(f'COPY predictions TO {sql_path(path)} (FORMAT PARQUET, COMPRESSION ZSTD)');con.close()
    result={'evaluated_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':'validation',
            'queries':len(frame),'sessions':int(frame.session_id.nunique()),'learners':scores,'references':reference_scores,
            'selected_learner':winner,'selected_reference':reference,'timing_seconds':timings,
            'paired_comparisons':comparisons(frame,saved[winner+'_rank'].to_numpy(),reference),
            'predictions_sha256':sha(path),'models_manifest_sha256':sha(REPORT/'models.json'),
            'feature_manifest_sha256':sha(REPORT/'validation-features.json'),
            'config_sha256':sha(CONFIG_PATH),'model_code_sha256':sha(__file__),
            'coverage_unchanged':True,'final_accessed':False,'aws_spend_usd':0.0}
    write_json(REPORT/'validation.json',result)
    selected_record=next(r for r in json.loads((REPORT/'models.json').read_text())['models'] if r['spec']['name']==winner)
    write_json(REPORT/'selection.json',{'selected_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'selected_learner':winner,'selected_reference':reference,'selected_artifact_sha256':selected_record['artifact_sha256'],
        'validation_sha256':sha(REPORT/'validation.json'),'models_manifest_sha256':sha(REPORT/'models.json'),
        'config_sha256':sha(CONFIG_PATH),'model_code_sha256':sha(__file__),
        'stress_scores_opened':False,'final_accessed':False,'aws_spend_usd':0.0})
    print(f'Frozen validation selection: {winner}; strongest refreshed reference: {reference}',flush=True)


def stress():
    if (REPORT/'development_stress.json').exists():
        raise FileExistsError('Selected learner stress scores already opened')
    selected=json.loads((REPORT/'selection.json').read_text())
    assert selected['config_sha256']==sha(CONFIG_PATH)
    assert selected['model_code_sha256']==sha(__file__)
    assert selected['validation_sha256']==sha(REPORT/'validation.json')
    folder,info=prepare_matrix('development_stress')
    con=duckdb.connect();frame=con.execute('SELECT * FROM read_parquet(?) ORDER BY query_id',[str(folder/'queries.parquet')]).fetchdf();con.close()
    x=np.load(folder/'features.npy',mmap_mode='r')
    record,bundle=next(load_models(selected['selected_learner']))
    assert record['artifact_sha256']==selected['selected_artifact_sha256']
    started=time.perf_counter()
    rank=model_target_ranks(bundle,x,frame.fusion_rank.to_numpy(dtype=int))
    assert np.array_equal(rank>0,frame.fusion_rank.to_numpy()>0)
    reference=selected['selected_reference'];score=summarize(frame,rank)
    refs={name:summarize(frame,frame[name+'_rank'].to_numpy()) for name in ['fusion',reference]}
    paired=comparisons(frame,rank,reference)
    checks={}
    for label,method in [('same_pool_fusion','fusion'),('strongest_refreshed_reference',reference)]:
        baseline=refs[method];a=score['overall'];b=baseline['overall']
        gain=a['mean_session_hit_at_10']-b['mean_session_hit_at_10']
        mrr=a['mean_session_mrr_at_10']/b['mean_session_mrr_at_10']-1
        difference=score['slices']['different_next_item']['click_hit_at_10']-baseline['slices']['different_next_item']['click_hit_at_10']
        interval=paired[label]['paired_hit10']['percentile_95_interval']
        rule=CONFIG['strong_result_rule']
        passed=gain>=rule['absolute_mean_session_hit10_gain'] and mrr>=rule['minimum_mean_session_mrr_relative_change'] and difference>=rule['minimum_different_item_click_hit10_change'] and interval[0]>0
        checks[label]={'mean_session_hit10_gain':gain,'mean_session_mrr_relative_change':mrr,'different_item_click_hit10_gain':difference,'passes_strong_rule':bool(passed)}
    frame['selected_learner_rank']=rank
    con=duckdb.connect();con.register('predictions',frame)
    path=LOCAL/'development_stress-predictions.parquet';con.execute(f'COPY predictions TO {sql_path(path)} (FORMAT PARQUET, COMPRESSION ZSTD)');con.close()
    result={'evaluated_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':'development_stress',
        'selected_learner':selected['selected_learner'],'selected_reference':reference,
        'queries':len(frame),'sessions':int(frame.session_id.nunique()),'learner':score,'references':refs,
        'paired_comparisons':paired,'decision':checks,'passes_strong_rule_against_both':all(v['passes_strong_rule'] for v in checks.values()),
        'score_seconds':time.perf_counter()-started,'selection_sha256':sha(REPORT/'selection.json'),
        'predictions_sha256':sha(path),'models_manifest_sha256':sha(REPORT/'models.json'),
        'feature_manifest_sha256':sha(REPORT/'development_stress-features.json'),
        'config_sha256':sha(CONFIG_PATH),'model_code_sha256':sha(__file__),
        'coverage_unchanged':True,'refitted_after_validation':False,'final_accessed':False,'aws_spend_usd':0.0}
    write_json(REPORT/'development_stress.json',result)
    print(json.dumps({'selected':selected['selected_learner'],'overall':score['overall'],'decision':checks},indent=2),flush=True)
