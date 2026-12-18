#!/usr/bin/env python3
"""Causal learned ranking, development only; no final or AWS route."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.reranking_data import require_split


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['snapshots','features','fit','validate','stress'])
    p.add_argument('--split')
    args=p.parse_args()
    if args.split is not None:
        require_split(args.split)
        if args.stage!='features':
            p.error('--split is only valid for the features stage')
    if args.stage=='snapshots':
        from retail_recommender.reranking_data import prepare_snapshots
        prepare_snapshots()
    elif args.stage=='features':
        if args.split is None:
            p.error('features requires --split')
        from retail_recommender.reranking_data import export_features
        export_features(args.split)
    else:
        from retail_recommender.reranking_models import fit,validate,stress
        {'fit':fit,'validate':validate,'stress':stress}[args.stage]()


if __name__=='__main__':
    main()
