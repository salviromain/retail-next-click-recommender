"""Same-cohort development scoring with misses and unfamiliar targets retained."""
from collections import OrderedDict
import datetime as dt
import json
import platform
import time

import numpy as np
import pandas as pd

from .baselines import load
from .data import LOCAL, REPORT, SETTINGS, SETTINGS_PATH, connect_snapshot, require_development_split, sha, sql_path, write_json


def metrics(frame, ranks, mask=None):
    if mask is None:
        mask=np.ones(len(frame),dtype=bool)
    selected=frame.loc[mask]
    rank=np.asarray(ranks)[mask]
    if not len(selected):
        return {'queries':0,'sessions':0}
    hit=(rank>0)&(rank<=10)
    rr=np.where(hit,1.0/np.maximum(rank,1),0.0)
    ndcg=np.where(hit,1.0/np.log2(np.maximum(rank,1)+1),0.0)
    codes,ids=pd.factorize(selected.session_id,sort=True)
    counts=np.bincount(codes)
    return {
        'queries':len(selected),'sessions':len(ids),
        'mean_session_hit_at_10':float(np.mean(np.bincount(codes,weights=hit)/counts)),
        'mean_session_mrr_at_10':float(np.mean(np.bincount(codes,weights=rr)/counts)),
        'click_hit_at_10':float(hit.mean()),'click_mrr_at_10':float(rr.mean()),
        'click_ndcg_at_10':float(ndcg.mean()),
        'click_hit_at_20':float(np.mean((rank>0)&(rank<=20))),
        'candidate_recall_at_100':float(np.mean((rank>0)&(rank<=100))),
        'candidate_recall_at_200':float(np.mean(rank>0)),
    }


def paired_interval(frame,a,b):
    delta=((a>0)&(a<=10)).astype(float)-((b>0)&(b<=10)).astype(float)
    codes,ids=pd.factorize(frame.session_id,sort=True)
    values=np.bincount(codes,weights=delta)/np.bincount(codes)
    rng=np.random.default_rng(SETTINGS['seed'])
    means=[]
    for _ in range(SETTINGS['bootstrap_replicates']//20):
        sample=rng.integers(len(values),size=(20,len(values)))
        means.extend(values[sample].mean(axis=1).tolist())
    return {'mean_session_hit10_difference':float(values.mean()),'percentile_95_interval':np.quantile(means,[.025,.975]).tolist(),
            'replicates':len(means),'sessions':len(ids),
            'caution':'Session resampling within one development week; shared products and temporal dependence remain. Descriptive, not causal.'}


def evaluate(split=None):
    requested=[split] if split else SETTINGS['evaluation_splits']
    for name in requested:
        require_development_split(name)
        if name not in SETTINGS['evaluation_splits']:
            raise ValueError('Only the declared validation and development-stress blocks can be scored here')
    for name in requested:
        if (REPORT/(name+'.json')).exists():
            raise FileExistsError(f'{name} already scored; keep original results and do not silently rerun/tune')
    model=load()
    for name in requested:
        if name=='development_stress' and not (REPORT/'baseline-selection.json').exists():
            raise ValueError('Freeze validation selection before inspecting development stress')
        con=connect_snapshot(name)
        query=con.execute('SELECT * FROM evaluation_queries WHERE split=? ORDER BY session_id,position',[name]).fetchdf()
        con.close()
        assert len(query)>0
        names=SETTINGS['models']
        ranks={m:np.zeros(len(query),dtype=np.int16) for m in names}
        coverage={m:set() for m in names}
        seen_target=np.zeros(len(query),dtype=bool)
        prefix_target=np.zeros(len(query),dtype=bool)
        frequency=np.zeros(len(query),dtype=np.int64)
        last=np.zeros(len(query),dtype=np.int64)
        rng=np.random.default_rng(SETTINGS['seed'])
        latency_at=set(rng.choice(len(query),min(SETTINGS['latency_queries_per_split'],len(query)),replace=False).tolist())
        timings=[]; cache=OrderedDict(); cache_hits=0
        t0=time.perf_counter()
        print(f'Scoring {name}: {len(query):,} queries, {query.session_id.nunique():,} identical sampled sessions for all methods',flush=True)
        for index,row in enumerate(query.itertuples(index=False)):
            prefix=[int(x) for x in row.prefix_items]
            key=tuple(prefix[-SETTINGS['prefix_context_limit']:])
            t=time.perf_counter()
            if key in cache and index not in latency_at:
                result=cache.pop(key);cache[key]=result;cache_hits+=1
            else:
                result=model.rank_all(prefix)
                cache[key]=result
                if len(cache)>256:
                    cache.popitem(last=False)
            if index in latency_at:
                timings.append((time.perf_counter()-t)*1000)
            predictions,_=result
            for method,items in predictions.items():
                try:
                    ranks[method][index]=items.index(int(row.target_item))+1
                except ValueError:
                    pass
                coverage[method].update(items[:10])
            ti=model.item_index.get(int(row.target_item))
            seen_target[index]=ti is not None
            frequency[index]=int(model.counts[ti]) if ti is not None else 0
            prefix_target[index]=int(row.target_item) in prefix
            last[index]=prefix[-1]
            if (index+1)%5000==0:
                elapsed=time.perf_counter()-t0
                print(f'{name}: {index+1:,}/{len(query):,} queries, {elapsed:.1f}s',flush=True)
        query['last_item']=last
        query['target_in_training']=seen_target
        query['target_training_clicks']=frequency
        query['target_in_prefix']=prefix_target
        different=query.target_item.to_numpy()!=last
        masks={
            'different_next_item':different,'repeated_current_item':~different,
            'target_unseen_in_training':~seen_target,'target_training_clicks_1_10':(frequency>0)&(frequency<=10),
            'target_training_clicks_11_100':(frequency>10)&(frequency<=100),
            'target_training_clicks_over_100':frequency>100,
            'prefix_length_1':query.position.to_numpy()==1,
            'prefix_length_2_5':query.position.between(2,5).to_numpy(),
            'prefix_length_over_5':query.position.to_numpy()>5,
        }
        days=pd.to_datetime(query.prediction_time).dt.strftime('%Y-%m-%d')
        scores={}
        known=set(model.items.tolist())
        for method,rank in ranks.items():
            query[method+'_rank']=rank
            scores[method]={'overall':metrics(query,rank),
                            'slices':{label:metrics(query,rank,mask) for label,mask in masks.items()},
                            'daily':{day:metrics(query,rank,(days==day).to_numpy()) for day in sorted(days.unique())},
                            'unique_recommended_top10_items':len(coverage[method]),
                            'known_training_catalog_coverage_at_10':len(coverage[method]&known)/len(known),
                            'unseen_recommended_top10_items':len(coverage[method]-known)}
        if name=='validation':
            winner=max(names,key=lambda n:(scores[n]['overall']['mean_session_hit_at_10'],scores[n]['overall']['mean_session_mrr_at_10'],-names.index(n)))
        else:
            winner=json.loads((REPORT/'baseline-selection.json').read_text())['selected_model']
        comparisons={ref:paired_interval(query,ranks[winner],ranks[ref]) for ref in names if ref!=winner}
        output=LOCAL/(name+'-predictions.parquet')
        con=connect_snapshot(name)
        con.register('saved_predictions',query.drop(columns=['prefix_items']))
        con.execute(f'COPY saved_predictions TO {sql_path(output)} (FORMAT PARQUET, COMPRESSION ZSTD)')
        con.close()
        result={
            'scored_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'split':name,
            'cohort':'Fixed seeded 20000-session sample; all eligible prefixes, no target filtering',
            'queries':len(query),'sessions':int(query.session_id.nunique()),
            'target_seen_in_training_fraction':float(seen_target.mean()),
            'same_current_item_fraction':float((~different).mean()),'models':scores,
            'selected_model_from_validation':winner,'paired_selected_vs_references':comparisons,
            'joint_uncached_warm_latency_ms':{'queries':len(timings),'p50':float(np.quantile(timings,.5)),'p95':float(np.quantile(timings,.95)),
                'scope':'All eight lists including fusion, loaded artifacts; result cache bypassed, no network. Not individual-method latency.'},
            'benchmark_seconds_including_metrics':time.perf_counter()-t0,'prefix_result_cache_hits':cache_hits,'result_cache_size':256,
            'hardware':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},
            'fit_manifest_sha256':sha(REPORT/'fit.json'),'dataset_manifest_sha256':sha(REPORT/'dataset.json'),
            'experiment_config_sha256':sha(SETTINGS_PATH),'evaluation_code_sha256':sha(__file__),
            'predictions_sha256':sha(output),'final_accessed':False,'aws_spend_usd':0.0,
        }
        write_json(REPORT/(name+'.json'),result)
        if name=='validation':
            write_json(REPORT/'baseline-selection.json',{
                'selected_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'selected_model':winner,
                'criterion':SETTINGS['selection'],'validation_result_sha256':sha(REPORT/'validation.json'),
                'fit_manifest_sha256':sha(REPORT/'fit.json'),'parameters_changed_after_validation':False,
                'final_accessed':False,'note':'Development reference selection, not authorization to score final test.'})
        print(json.dumps({'split':name,'models':{n:m['overall'] for n,m in scores.items()},'validation_selected':winner,'joint_latency_ms':result['joint_uncached_warm_latency_ms']},indent=2),flush=True)
