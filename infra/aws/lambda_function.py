"""Private synchronous inference; one verified S3 model download per cold start."""
import ctypes
import hashlib
import math
import os
from pathlib import Path
import shutil
import stat
import tempfile
import time
import types
import zipfile

MODEL = None
FILES = {'core.py', 'runtime.py', 'model.txt', 'scaler.npz', 'retrieval.npz',
         'requirements.txt', 'manifest.json'}


def validate_event(event):
    if not isinstance(event, dict) or set(event) - {'items', 'elapsed_seconds', 'top_k'}:
        raise ValueError('Invalid request')
    items = event.get('items')
    elapsed = event.get('elapsed_seconds')
    top_k = event.get('top_k', 10)
    if not isinstance(items, list) or not 1 <= len(items) <= 256:
        raise ValueError('Invalid request')
    if any(type(item) is not int or not 0 < item <= 9223372036854775807 for item in items):
        raise ValueError('Invalid request')
    if (type(elapsed) not in (int, float) or not 0 <= elapsed <= 1e9 or
            not math.isfinite(elapsed) or (len(items) == 1 and elapsed != 0)):
        raise ValueError('Invalid request')
    if type(top_k) is not int or not 1 <= top_k <= 10:
        raise ValueError('Invalid request')


def s3_client():
    # Construct only inside an invoked Lambda, never during local planning/import.
    import boto3
    from botocore.config import Config
    return boto3.client('s3', region_name=os.environ['AWS_REGION'], config=Config(
        connect_timeout=3, read_timeout=10, max_pool_connections=1,
        retries={'mode': 'standard', 'total_max_attempts': 2}))


def unpack(archive, folder):
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if (len(entries) != len(FILES) or {v.filename for v in entries} != FILES or
                sum(v.file_size for v in entries) > 100*1024**2 or
                any(stat.S_ISLNK(v.external_attr >> 16) or v.is_dir() for v in entries)):
            raise ValueError('Invalid model archive layout')
        for entry in entries:
            with source.open(entry) as reader, (folder / entry.filename).open('wb') as writer:
                shutil.copyfileobj(reader, writer, length=1024*1024)


def preload_native():
    for name in ['libgcc_s.so.1', 'libstdc++.so.6', 'libgomp.so.1']:
        ctypes.CDLL(str(Path(__file__).resolve().parent / 'lib' / name), mode=ctypes.RTLD_GLOBAL)


def load_model():
    global MODEL
    if MODEL is not None:
        return MODEL
    folder = Path(tempfile.mkdtemp(prefix='retail-model-', dir='/tmp'))
    archive = folder / 'bundle.zip'
    try:
        expected_bytes = int(os.environ['MODEL_ARCHIVE_BYTES'])
        if not 0 < expected_bytes <= 100*1024**2:
            raise ValueError('Invalid model archive bound')
        response = s3_client().get_object(Bucket=os.environ['MODEL_BUCKET'], Key=os.environ['MODEL_KEY'],
                                         ExpectedBucketOwner=os.environ['MODEL_BUCKET_OWNER'])
        body = response['Body']
        h = hashlib.sha256(); count = 0
        try:
            if response.get('ContentLength') != expected_bytes:
                raise ValueError('Model length mismatch')
            with archive.open('wb') as writer:
                while block := body.read(1024*1024):
                    count += len(block)
                    if count > expected_bytes:
                        raise ValueError('Model stream exceeds bound')
                    h.update(block); writer.write(block)
        finally:
            body.close()
        if count != expected_bytes or h.hexdigest() != os.environ['MODEL_ARCHIVE_SHA256']:
            raise ValueError('Model archive integrity failure')
        unpack(archive, folder)
        archive.unlink()
        manifest = folder / 'manifest.json'
        if hashlib.sha256(manifest.read_bytes()).hexdigest() != os.environ['MODEL_MANIFEST_SHA256']:
            raise ValueError('Model manifest integrity failure')
        preload_native()
        # Execute only source inside the externally pinned archive, never .pyc.
        runtime = types.ModuleType('retail_bundle_runtime')
        runtime.__file__ = str(folder / 'runtime.py')
        exec(compile((folder / 'runtime.py').read_bytes(), runtime.__file__, 'exec'), runtime.__dict__)
        MODEL = runtime.Recommender(folder, os.environ['MODEL_MANIFEST_SHA256'])
        return MODEL
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def handler(event, context):
    if time.time() >= float(os.environ['DEMO_EXPIRES_AT']):
        return {'error': {'code': 'DEMO_EXPIRED'}}
    try:
        validate_event(event)
    except ValueError:
        return {'error': {'code': 'INVALID_REQUEST'}}
    return load_model().recommend(event)
