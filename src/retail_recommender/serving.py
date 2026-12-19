"""Standalone, read-only serving runtime. Copied verbatim into the local bundle.

No repository configuration, training database, pickle, network or AWS imports.
Bundle hashes detect accidental changes; only load bundles from a trusted source.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import time
import types

import lightgbm as lgb
import numpy as np
from scipy import sparse


PAYLOAD_FILES = {'core.py', 'runtime.py', 'requirements.txt', 'model.txt',
                 'scaler.npz', 'retrieval.npz'}
MAX_PREFIX_LENGTH = 256


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def validate_request(request):
    if not isinstance(request, dict) or set(request) - {'items', 'elapsed_seconds', 'top_k'}:
        raise ValueError('Expected items, elapsed_seconds and optional top_k only')
    items = request.get('items')
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_PREFIX_LENGTH:
        raise ValueError('items must contain 1 to 256 ordered observed item IDs')
    if any(type(item) is not int or not 0 < item <= np.iinfo(np.int64).max for item in items):
        raise ValueError('Item IDs must be positive signed-64-bit integers; no strings or booleans')
    elapsed = request.get('elapsed_seconds')
    if type(elapsed) not in (int, float) or not 0 <= elapsed <= 1e9 or not math.isfinite(elapsed):
        raise ValueError('elapsed_seconds must be a finite number between 0 and 1e9')
    if len(items) == 1 and elapsed != 0:
        raise ValueError('A one-click prefix must have elapsed_seconds=0')
    top_k = request.get('top_k', 10)
    if type(top_k) is not int or not 1 <= top_k <= 10:
        raise ValueError('top_k must be an integer from 1 to 10')
    return items, float(elapsed), top_k


class Recommender:
    """One immutable snapshot per instance, no request cache or online updates."""

    def __init__(self, bundle_path, expected_manifest_sha256=None):
        started = time.perf_counter()
        self.folder = Path(bundle_path).resolve()
        manifest_file = self.folder / 'manifest.json'
        self.manifest_sha256 = sha256(manifest_file)
        if expected_manifest_sha256 and self.manifest_sha256 != expected_manifest_sha256:
            raise ValueError('Manifest does not match the externally pinned SHA-256')
        self.manifest = json.loads(manifest_file.read_text())
        if self.manifest.get('schema_version') != 1 or set(self.manifest['files']) != PAYLOAD_FILES:
            raise ValueError('Unsupported or incomplete bundle')
        for name, record in self.manifest['files'].items():
            path = self.folder / name
            if path.is_symlink() or path.stat().st_size != record['bytes'] or sha256(path) != record['sha256']:
                raise ValueError('Bundle integrity check failed: ' + name)
        if sha256(__file__) != self.manifest['files']['runtime.py']['sha256']:
            raise ValueError('Runtime differs from the sealed bundle runtime')
        self.hash_verification_seconds = time.perf_counter() - started
        # Compile the checked source directly: an old or unsealed .pyc must never
        # substitute for the core.py bytes verified above.
        core = types.ModuleType('_frozen_retail_core')
        source = self.folder / 'core.py'
        exec(compile(source.read_bytes(), str(source), 'exec'), core.__dict__)
        self.core = core
        if self.manifest['features'] != core.FEATURES:
            raise ValueError('Feature schema/order mismatch')
        with np.load(self.folder / 'scaler.npz', allow_pickle=False) as values:
            self.mean, self.scale = values['mean'], values['scale']
        if (self.mean.dtype != np.float32 or self.scale.dtype != np.float32 or
                self.mean.shape != (len(core.FEATURES),) or self.scale.shape != self.mean.shape or
                not np.isfinite(self.mean).all() or not np.isfinite(self.scale).all() or
                not (self.scale > 0).all()):
            raise ValueError('Invalid frozen scaler')
        with np.load(self.folder / 'retrieval.npz', allow_pickle=False) as data:
            def matrix(name):
                return sparse.csr_matrix((data[name + '_data'], data[name + '_indices'],
                                          data[name + '_indptr']), shape=tuple(data[name + '_shape']))

            def table(name):
                keys = data[name + '_keys']; offsets = data[name + '_indptr']
                ids = data[name + '_indices']; scores = data[name + '_data']
                return {int(key): (ids[offsets[i]:offsets[i+1]], scores[offsets[i]:offsets[i+1]])
                        for i, key in enumerate(keys)}

            self.retriever = core.BehavioralModels(
                data['items'], data['popularity'], data['counts'], data['support'],
                matrix('sessions'), data['session_ids'], table('transition'), table('decayed'),
                matrix('cosine'), matrix('shrunk'))
        self.booster = lgb.Booster(model_file=str(self.folder / 'model.txt'))
        if self.booster.feature_name() != core.FEATURES or self.booster.num_trees() != 200:
            raise ValueError('Selected booster identity/schema mismatch')
        self.initialization_seconds = time.perf_counter() - started

    def _compute(self, items, elapsed_seconds):
        """Label-free internals exposed only for development parity verification."""
        rankings, native = self.retriever.rank_all(items)
        frame = self.core.candidate_features(self.retriever, items, elapsed_seconds, rankings, native)
        if len(frame) != 200 or not frame.candidate_item.is_unique:
            raise ValueError('Expected exactly 200 unique candidates')
        raw = frame[self.core.FEATURES].to_numpy(dtype=np.float32)
        transformed = self.core.transform_features(raw)
        scaled = (transformed - self.mean) / self.scale
        scores = self.booster.predict(scaled, num_threads=2)
        if scores.shape != (200,) or not np.isfinite(scores).all():
            raise ValueError('Invalid model scores')
        return frame, raw, transformed, scores, native

    def recommend(self, request):
        started = time.perf_counter()
        items, elapsed, top_k = validate_request(request)
        frame, _, _, scores, native = self._compute(items, elapsed)
        # Exact offline policy: score descending, stable original fusion order on ties.
        order = np.argsort(-scores, kind='stable')[:top_k]
        source_ranks = {source: {int(item): r for r, item in enumerate(values, 1)}
                        for source, values in native.items()}
        recommendations = []
        for rank, index in enumerate(order, 1):
            row = frame.iloc[int(index)]; item = int(row.candidate_item)
            signals = {source: {'rank': source_ranks[source][item], 'score': float(values[item])}
                       for source, values in native.items() if item in values}
            recommendations.append({
                'item_id': item, 'rank': rank, 'score': float(scores[index]),
                'signals': signals, 'historical_clicks': int(row.training_clicks),
                'in_observed_prefix': bool(row.candidate_in_prefix)})
        unknown = sum(item not in self.retriever.item_index for item in items)
        return {
            'model_version': self.manifest['package_id'], 'manifest_sha256': self.manifest_sha256,
            'snapshot_cutoff_exclusive': self.manifest['snapshot']['cutoff_exclusive'],
            'recommendations': recommendations, 'unknown_prefix_items': unknown,
            'fallback': 'prefix_and_popularity' if unknown == len(items) else None,
            'score_meaning': 'Ranking preference, not a calibrated click probability',
            'inference_ms': (time.perf_counter() - started) * 1000}


def main():
    parser = argparse.ArgumentParser(description='Local frozen next-click inference; no network access')
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--manifest-sha256', required=True, help='Trusted manifest hash from the packaging report')
    parser.add_argument('--request', required=True, help='JSON object with items and elapsed_seconds')
    args = parser.parse_args()
    # Validate before paying model initialization cost for malformed input.
    request = json.loads(args.request)
    validate_request(request)
    model = Recommender(args.bundle, args.manifest_sha256)
    print(json.dumps(model.recommend(request), allow_nan=False))


if __name__ == '__main__':
    main()
