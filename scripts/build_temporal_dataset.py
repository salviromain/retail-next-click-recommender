#!/usr/bin/env python3
"""Build only the permitted development blocks; no AWS or final test."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from retail_recommender.data import build
if __name__=='__main__':
    build()
