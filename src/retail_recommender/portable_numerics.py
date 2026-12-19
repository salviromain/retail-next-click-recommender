"""Defined binary32 norm reduction, independent of BLAS/vector reduction order.

The serving query is at most 20 finite binary32 recency weights. Preserve its
input/output dtype: form binary64 products, accumulate with math.fsum, round the
sum once to binary32, then sqrt and round to binary32. Do not round API signals
or introduce a tolerance into candidate selection.
"""
import math
import struct


def round_binary32(value):
    return struct.unpack('!f', struct.pack('!f', float(value)))[0]


def deterministic_float32_norm(values):
    values = [float(value) for value in values]
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Norm inputs must be finite')
    squares = math.fsum(value * value for value in values)
    return round_binary32(math.sqrt(round_binary32(squares)))
