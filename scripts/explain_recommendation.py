#!/usr/bin/env python3
"""Explain candidates for supplied observed item IDs; no evaluation labels needed."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.baselines import load


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--items',nargs='+',type=int,required=True)
    p.add_argument('--top',type=int,default=3)
    args=p.parse_args()
    if not 1<=args.top<=10:
        p.error('--top must be between 1 and 10')
    if len(args.items)>200 or any(item<=0 for item in args.items):
        p.error('Supply at most 200 positive observed item IDs')
    model=load()
    ranking,_=model.rank_all(args.items)
    print(json.dumps({'observed_prefix':args.items,'method':'fusion','recommendations':[model.explain(args.items,item) for item in ranking['fusion'][:args.top]]},indent=2))


if __name__=='__main__':
    main()
