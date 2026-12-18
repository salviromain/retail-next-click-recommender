#!/usr/bin/env python3
"""Local baseline stages; no final-test route or AWS client."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import SETTINGS, require_development_split


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['fit','evaluate','export'])
    p.add_argument('--split',default=None)
    args=p.parse_args()
    if args.split is not None:
        require_development_split(args.split)  # Before any artifact/database load.
    if args.stage=='fit':
        from retail_recommender.baselines import fit
        fit()
    elif args.stage=='evaluate':
        from retail_recommender.evaluation import evaluate
        evaluate(args.split)
    else:
        from retail_recommender.training import export
        export()


if __name__=='__main__':
    main()
