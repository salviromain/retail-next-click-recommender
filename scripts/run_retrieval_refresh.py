#!/usr/bin/env python3
"""Run only declared development refresh stages; no AWS or final-test entry point."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.refresh import CONFIG, evaluate, fit, require_split


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['fit','evaluate'])
    parser.add_argument('--split')
    args=parser.parse_args()
    if args.split is not None:
        require_split(args.split)  # Fail before model/manifest/database access.
    if args.stage=='fit':
        if args.split is not None:
            parser.error('Fit uses the complete declared daily schedule; omit --split')
        fit()
    else:
        evaluate(args.split)


if __name__=='__main__':
    main()
