#!/usr/bin/env python3
"""Feature-family ablation stages, exclusively on declared development artifacts."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from retail_recommender.ablation import require_split


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'fit', 'evaluate'])
    parser.add_argument('--split')
    args = parser.parse_args()
    if args.split is not None:
        require_split(args.split, evaluation=True)
        if args.stage != 'evaluate':
            parser.error('--split is only valid for evaluate')
    if args.stage == 'evaluate':
        if args.split is None:
            parser.error('evaluate requires --split')
        from retail_recommender.ablation_evaluation import evaluate
        evaluate(args.split)
    else:
        from retail_recommender.ablation import prepare, fit
        {'prepare': prepare, 'fit': fit}[args.stage]()


if __name__ == '__main__':
    main()
