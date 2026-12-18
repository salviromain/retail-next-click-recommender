#!/usr/bin/env python3
"""Develop on old dates, freeze artifacts, then evaluate the fresh holdout once.

No AWS client or paid service. All individual text/predictions stay local.
"""

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import pickle
import re
import warnings

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import Normalizer, OneHotEncoder, OrdinalEncoder, StandardScaler
from threadpoolctl import threadpool_limits

import assess_recall_signal as study
from assess_next_campaign import HISTORY, label_next_campaign
from verify_nhtsa import base_stats, fields, records


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config/text-holdout.json"
CFG = json.loads(CONFIG_PATH.read_text())
LOCAL = ROOT / "data/processed/text_holdout"
OUT = ROOT / "reports/text_holdout"
NUM = study.NUM + HISTORY
ROSTER = sorted(set(study.CONFIG["vehicle_models"]) | {name for names in study.CONFIG["vehicle_models"].values() for name in names}, key=len, reverse=True)
ROSTER_RE = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(x.lower()) for x in ROSTER) + r")(?!\w)")


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        while block := f.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def day(value):
    return dt.date.fromisoformat(value).toordinal()


def normalized_text(text):
    text = str(text).lower()
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"\b\d{2}[vtec]\d{6}\b", " ", text)
    text = ROSTER_RE.sub(" ", text)
    text = re.sub(r"\b(?=\w{10,}\b)(?=\w*\d)\w+\b", " ", text)
    text = re.sub(r"\b\d+\b", " ", text)
    return " ".join(text.split())


def mature_before(anchor, before):
    return anchor + study.CONFIG["horizon_days"] + CFG["outcome_delay_buffer_days"] < before


def old_inputs():
    return study.load_inputs()


def fresh_complaints():
    path = ROOT / "data/raw/COMPLAINTS_RECEIVED_2025-2026.zip"
    stats = base_stats()
    rows = []
    for row in records(path, fields(ROOT / "data/raw/CMPL.txt"), stats):
        key = study.vehicle(row)
        if key is None or row["PROD_TYPE"] != "V":
            continue
        received, added = study.ordinal(row["LDATE"]), study.ordinal(row["DATEA"])
        if received is None or added is None or "\ufffd" in row["CDESCR"]:
            continue
        available = max(received, added)
        # Do not even transform narrative records unavailable to the holdout.
        if available + CFG["scenario"]["availability_lag_days"] > day(CFG["holdout_end"]):
            continue
        root = study.textkey(row["COMPDESC"].split(":", 1)[0])
        rows.append((key,root,row["ODINO"],available,row["CRASH"]=="Y",row["FIRE"]=="Y",study.count_positive(row["INJURED"]),study.count_positive(row["DEATHS"]),bool(re.search(r"\brecall",row["CDESCR"],re.I)),row["CDESCR"]))
    assert stats["malformed_rows"] == 0
    frame = pd.DataFrame(rows,columns=["entity","root","odi","available","crash","fire","injury","fatal","mentions_recall","narrative"])
    meta=json.loads(path.with_suffix(path.suffix+".metadata.json").read_text())
    meta.update(sha256=sha(path),bytes=path.stat().st_size,eligible_parsed_rows=len(frame),parse_audit=dict(stats))
    return frame, meta


def combine_complaints(old, fresh):
    both = pd.concat([old,fresh],ignore_index=True)
    return both.groupby(["entity","root","odi"],as_index=False,sort=True).agg({"available":"max","crash":"max","fire":"max","injury":"max","fatal":"max","mentions_recall":"max","narrative":"first"})


def panel_for(complaints,events,years,start,end,cutoff):
    saved = study.CONFIG
    study.CONFIG = dict(saved,train_years=years,validation_years=[],test_years=[],outcome_cutoff=cutoff)
    try:
        panel,_=study.build_panel(complaints,{},CFG["scenario"])
        panel=label_next_campaign(panel,events)
    finally:
        study.CONFIG=saved
    panel=panel.loc[panel.anchor.between(day(start),day(end))].reset_index(drop=True)
    assert len(panel)>0
    assert (panel.anchor+365+CFG["outcome_delay_buffer_days"] <= day(CFG["snapshot_as_of"])).all()
    return panel


def corpus_and_membership(complaints,panel):
    docs = complaints.loc[(~complaints.mentions_recall) & complaints.root.isin(study.CONFIG["components"])].copy()
    docs["available"] += CFG["scenario"]["availability_lag_days"]
    docs=docs.loc[docs.available.between(int(panel.anchor.min())-365,int(panel.anchor.max()))].sort_values(["entity","root","available","odi"]).reset_index(drop=True)
    grouped={key:group for key,group in docs.groupby(["entity","root"],sort=True)}
    rr,cc=[],[]
    anchors_all=panel.anchor.to_numpy()
    for key,indexes in panel.groupby(["entity","root"],sort=True).indices.items():
        group=grouped.get(key)
        if group is None:
            continue
        dates=group.available.to_numpy()
        anchors=anchors_all[indexes]
        left=np.searchsorted(dates,anchors-365,side="right")
        right=np.searchsorted(dates,anchors,side="right")
        counts=right-left
        if counts.sum()==0:
            continue
        rr.append(np.repeat(indexes,counts))
        ids=group.index.to_numpy()
        cc.append(np.concatenate([ids[l:r] for l,r in zip(left,right) if r>l]))
    row=np.concatenate(rr) if rr else np.array([],dtype=int)
    col=np.concatenate(cc) if cc else np.array([],dtype=int)
    membership=sparse.csr_matrix((np.ones(len(row),dtype=np.float32),(row,col)),shape=(len(panel),len(docs)))
    np.testing.assert_array_equal(np.asarray(membership.sum(axis=1)).ravel(),panel.raw_n365.to_numpy())
    if len(row):
        available=docs.available.to_numpy()[col]
        assert np.all(available<=anchors_all[row])
        assert np.all(available>anchors_all[row]-365)
    docs["clean_text"] = docs.narrative.map(normalized_text)
    return docs,membership


def fit_vectorizer(docs,membership,indexes):
    used=np.unique(membership[indexes].indices)
    contributing=docs.iloc[used].drop_duplicates(["entity","odi"])
    text=CFG["text"]
    vectorizer=TfidfVectorizer(max_features=text["max_features"],min_df=text["min_df"],max_df=text["max_df"],ngram_range=tuple(text["ngram_range"]),sublinear_tf=text["sublinear_tf"],dtype=np.float32)
    vectorizer.fit(contributing.clean_text)
    info={"fit_unique_complaints":len(contributing),"fit_available_date_max":int(contributing.available.max()),"vocabulary_terms":len(vectorizer.vocabulary_),"fit_text_hashes":sorted({hashlib.sha256(x.encode()).hexdigest() for x in contributing.clean_text})}
    return vectorizer,info


def aggregate_text(vectorizer,docs,membership):
    vectors=vectorizer.transform(docs.clean_text)
    result=membership@vectors
    result=Normalizer(copy=False).fit_transform(result).astype(np.float32)
    print(f"Text matrix {result.shape}, {result.nnz:,} nonzero entries",flush=True)
    return result


def metadata_encoder(boosting=False):
    if boosting:
        return ColumnTransformer([("cat",OrdinalEncoder(handle_unknown="use_encoded_value",unknown_value=np.nan),study.CAT),("num","passthrough",NUM)])
    return ColumnTransformer([("cat",OneHotEncoder(handle_unknown="ignore",dtype=np.float32),study.CAT),("num",StandardScaler(),NUM)],sparse_threshold=1.0)


def logistic(c):
    return LogisticRegression(alpha=1/c,solver="liblinear",max_iter=500,random_state=CFG["seed"])


def rank_score(name,panel):
    if name=="complaint_count":
        return panel.raw_n365.to_numpy()
    if name=="complaint_growth":
        return panel.raw_n90.to_numpy()/(1+panel.raw_previous90.to_numpy())*np.log1p(panel.raw_n90.to_numpy())
    raise ValueError(name)


def score_model(spec,meta,text):
    if spec["kind"]=="rank":
        raise ValueError("Use rank_score with the original panel")
    x=meta if spec["kind"]!="text" else sparse.hstack([meta,text*spec["text_weight"]],format="csr")
    return spec["model"].predict_proba(x)[:,1]


def score_key(m):
    return (m["campaigns_caught"],m["average_precision"],m["precision_at_20"])


def save_pickle(path,value):
    with path.open("wb") as f:
        pickle.dump(value,f,protocol=pickle.HIGHEST_PROTOCOL)


def load_pickle(path):
    with path.open("rb") as f:
        return pickle.load(f)


def develop():
    if (OUT/"holdout-results.json").exists() or (OUT/"selection.json").exists():
        raise SystemExit("A selection is already frozen. Do not retune this experiment; use the saved artifacts.")
    LOCAL.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    assert mature_before(day(CFG["train_end"]),day(CFG["validation_start"]))
    assert mature_before(day(CFG["refit_end"]),day(CFG["holdout_start"]))
    old,events,audits,sources=old_inputs()
    panel=panel_for(old,events,list(range(2016,2024)),CFG["refit_start"],CFG["refit_end"],"2024-12-31")
    train=np.flatnonzero(panel.anchor.between(day(CFG["train_start"]),day(CFG["train_end"])))
    valid=np.flatnonzero(panel.anchor.between(day(CFG["validation_start"]),day(CFG["validation_end"])))
    docs,membership=corpus_and_membership(old,panel)
    vec,vec_info=fit_vectorizer(docs,membership,train)
    assert vec_info["fit_available_date_max"]<=day(CFG["train_end"])
    text=aggregate_text(vec,docs,membership)
    del membership
    enc=metadata_encoder()
    enc.fit(panel.iloc[train])
    meta=enc.transform(panel).astype(np.float32)
    outcomes=panel.y.to_numpy()
    validation=panel.iloc[valid]
    choices={}
    for name in ["complaint_count","complaint_growth"]:
        choices[name]={"kind":"rank","name":name,"validation":study.metrics(validation,rank_score(name,validation))}
    for c in CFG["text"]["regularization_C"]:
        name=f"structured_logistic_C{c:g}"
        print(f"Development: {name}",flush=True)
        model=logistic(c).fit(meta[train],outcomes[train])
        choices[name]={"kind":"logistic","name":name,"C":c,"validation":study.metrics(validation,model.predict_proba(meta[valid])[:,1])}
    print("Development: structured_boosting",flush=True)
    benc=metadata_encoder(boosting=True)
    benc.fit(panel.iloc[train])
    bx=benc.transform(panel)
    boost=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=7,learning_rate=.08,min_samples_leaf=50,l2_regularization=10,categorical_features=[0,1,2],early_stopping=False,random_state=CFG["seed"])
    boost.fit(bx[train],outcomes[train])
    choices["structured_boosting"]={"kind":"boosting","name":"structured_boosting","validation":study.metrics(validation,boost.predict_proba(bx[valid])[:,1])}
    del bx,benc,boost
    for weight in CFG["text"]["text_weights"]:
        tx=sparse.hstack([meta,text*weight],format="csr")
        for c in CFG["text"]["regularization_C"]:
            name=f"text_C{c:g}_weight{weight:g}"
            print(f"Development: {name}",flush=True)
            model=logistic(c).fit(tx[train],outcomes[train])
            choices[name]={"kind":"text","name":name,"C":c,"text_weight":weight,"validation":study.metrics(validation,model.predict_proba(tx[valid])[:,1])}
        del tx
    selected_baseline=max([n for n,s in choices.items() if s["kind"]!="text"],key=lambda n:score_key(choices[n]["validation"]))
    selected_logistic=max([n for n,s in choices.items() if s["kind"]=="logistic"],key=lambda n:score_key(choices[n]["validation"]))
    selected_text=max([n for n,s in choices.items() if s["kind"]=="text"],key=lambda n:score_key(choices[n]["validation"]))
    print(f"Frozen choices: baseline={selected_baseline}; structured logistic={selected_logistic}; text={selected_text}",flush=True)
    del text,meta,enc
    # Refit only after choices are fixed. Every label has matured before 2025.
    docs,membership=corpus_and_membership(old,panel)
    vec,info=fit_vectorizer(docs,membership,np.arange(len(panel)))
    text=aggregate_text(vec,docs,membership)
    del membership
    enc=metadata_encoder().fit(panel)
    meta=enc.transform(panel).astype(np.float32)
    fitted={}
    for name in dict.fromkeys([selected_baseline,selected_logistic,selected_text]):
        spec=dict(choices[name])
        print(f"Final refit: {name}",flush=True)
        if spec["kind"]=="rank":
            fitted[name]=spec
            continue
        if spec["kind"]=="boosting":
            transform=metadata_encoder(boosting=True).fit(panel)
            model=HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=7,learning_rate=.08,min_samples_leaf=50,l2_regularization=10,categorical_features=[0,1,2],early_stopping=False,random_state=CFG["seed"])
            model.fit(transform.transform(panel),outcomes)
            spec["encoder"]=transform
        else:
            x=meta if spec["kind"]=="logistic" else sparse.hstack([meta,text*spec["text_weight"]],format="csr")
            model=logistic(spec["C"]).fit(x,outcomes)
        spec["model"]=model
        fitted[name]=spec
    save_pickle(LOCAL/"artifacts.pickle",{"vectorizer":vec,"encoder":enc,"fitted":fitted,"fit_text_hashes":info.pop("fit_text_hashes")})
    reference_campaigns=sorted(study.campaigns_in(panel))
    selection={
        "frozen_at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
        "config":CFG,"config_sha256":sha(CONFIG_PATH),"script_sha256":sha(Path(__file__)),
        "artifacts_sha256":sha(LOCAL/"artifacts.pickle"),"sources":sources,
        "selected_baseline":selected_baseline,"selected_structured_logistic":selected_logistic,"selected_text":selected_text,
        "candidates":choices,"refit_rows":len(panel),"training_rows":len(train),"validation_rows":len(valid),
        "refit_campaigns":reference_campaigns,"vocabulary":info,
        "holdout_performance_opened":False,"aws_spend_usd":0.0,
        "runtime":{"numpy":np.__version__,"pandas":pd.__version__},
    }
    (OUT/"selection.json").write_text(json.dumps(selection,indent=2,default=study.json_default)+"\n")
    print(f"Frozen selection: {OUT/'selection.json'}",flush=True)


def paired_campaign_interval(frame,text_scores,base_scores,samples=2000):
    a=study.campaigns_in(study.top_alerts(frame,text_scores,CFG["alerts_per_month"]))
    b=study.campaigns_in(study.top_alerts(frame,base_scores,CFG["alerts_per_month"]))
    ids=sorted(study.campaigns_in(frame))
    values=np.array([int(c in a)-int(c in b) for c in ids])
    if not ids:
        return {"campaigns":0,"point_difference":None,"interval":None}
    rng=np.random.default_rng(CFG["seed"])
    means=values[rng.integers(0,len(ids),size=(samples,len(ids)))].mean(axis=1)
    return {"campaigns":len(ids),"point_difference":float(values.mean()),"interval":[float(x) for x in np.quantile(means,[.025,.975])],"caution":"Paired administrative-campaign bootstrap conditional on frozen alerts; related campaigns are not independent. Descriptive only."}


def evaluate(reproduce=False):
    selection=json.loads((OUT/"selection.json").read_text())
    if (OUT/"holdout-results.json").exists() and not reproduce:
        raise SystemExit("Holdout already opened. Only --reproduce with the same locked artifacts is allowed.")
    assert selection["config_sha256"]==sha(CONFIG_PATH)
    assert selection["script_sha256"]==sha(Path(__file__))
    assert selection["artifacts_sha256"]==sha(LOCAL/"artifacts.pickle")
    assert mature_before(day(CFG["holdout_end"]),day(CFG["snapshot_as_of"])+1)
    artifacts=load_pickle(LOCAL/"artifacts.pickle")
    old,events,_,sources=old_inputs()
    for name,meta in selection["sources"].items():
        assert meta["sha256"]==sources[name]["sha256"]
    fresh,meta=fresh_complaints()
    combined=combine_complaints(old,fresh)
    panel=panel_for(combined,events,[2025],CFG["holdout_start"],CFG["holdout_end"],CFG["snapshot_as_of"])
    docs,membership=corpus_and_membership(combined,panel)
    text=aggregate_text(artifacts["vectorizer"],docs,membership)
    meta_x=artifacts["encoder"].transform(panel).astype(np.float32)
    scores={}
    result={"evaluated_at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"selection_sha256":sha(OUT/"selection.json"),"config":CFG,"fresh_source":meta,"models":{},"aws_spend_usd":0.0}
    for name,spec in artifacts["fitted"].items():
        if spec["kind"]=="rank":
            predicted=rank_score(name,panel)
        elif spec["kind"]=="boosting":
            predicted=spec["model"].predict_proba(spec["encoder"].transform(panel))[:,1]
        else:
            predicted=score_model(spec,meta_x,text)
        scores[name]=predicted
        result["models"][name]=study.metrics(panel,predicted)
    text_name=selection["selected_text"]
    base_name=selection["selected_baseline"]
    result["selected_text"]=text_name
    result["selected_baseline"]=base_name
    result["selected_structured_logistic"]=selection["selected_structured_logistic"]
    result["paired_campaign_recall_difference"]=paired_campaign_interval(panel,scores[text_name],scores[base_name])
    result["paired_ap_difference"]=study.paired_bootstrap(panel,scores[text_name],scores[base_name])
    result["blocks"]={}
    months=np.array([dt.date.fromordinal(int(a)).month for a in panel.anchor])
    for label,mask in [("January-April",months<=4),("May-August",months>=5)]:
        result["blocks"][label]={n:study.metrics(panel.loc[mask],p[mask]) for n,p in scores.items()}
    shared=study.campaigns_in(panel)&set(selection["refit_campaigns"])
    result["campaigns_shared_with_refit"]=sorted(shared)
    assert not shared,"Outcome campaigns overlap refit and holdout; inspect before making a fresh-test claim"
    used=np.unique(membership.indices)
    hashes={hashlib.sha256(x.encode()).hexdigest() for x in docs.iloc[used].clean_text}
    result["identical_normalized_text_hashes_shared_with_refit"]=len(hashes&set(artifacts["fit_text_hashes"]))
    result["unique_holdout_normalized_texts"]=len(hashes)
    result["holdout_rows"]=len(panel)
    result["holdout_months"]=int(panel.anchor.nunique())
    result["positive_prevalence"]=float(panel.y.mean())
    result["vocabulary_fit_available_date_max"]=selection["vocabulary"]["fit_available_date_max"]
    b=result["models"][base_name]
    t=result["models"][text_name]
    gain=t["average_precision"]/b["average_precision"]-1 if b["average_precision"] else None
    promising=t["campaigns_caught"]>=b["campaigns_caught"]+2 and gain is not None and gain>=.10 and t["precision_at_20"]>=b["precision_at_20"]-.02
    interval=result["paired_campaign_recall_difference"]["interval"]
    result["decision"]={"meets_promising_candidate_rule":bool(promising),"relative_average_precision_gain":gain,"meets_stronger_interval_rule":bool(promising and interval and interval[0]>0),"note":"Apply frozen criteria; no replacement model is selected after this test."}
    predictions=panel[["anchor","entity","family","root","y","campaign","recall_date","raw_n365"]].copy()
    for n,p in scores.items():
        predictions[n]=p
    predictions.to_csv(LOCAL/"holdout-predictions.csv",index=False)
    (OUT/"holdout-results.json").write_text(json.dumps(result,indent=2,default=study.json_default)+"\n")
    print(json.dumps({"models":result["models"],"decision":result["decision"],"campaign_interval":result["paired_campaign_recall_difference"]},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["develop","evaluate"])
    parser.add_argument("--reproduce",action="store_true")
    args=parser.parse_args()
    with threadpool_limits(limits=2):
        develop() if args.stage=="develop" else evaluate(args.reproduce)


if __name__=="__main__":
    main()
