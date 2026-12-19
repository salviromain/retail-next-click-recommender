# Initial fail-fast Linux compatibility attempt

These are historical build/reference/diagnostic records, not the completed acceptance result. The original strict worker stopped at a session-neighbor explanation-float mismatch. Its config, source files, image and private inputs remain under ignored data/processed/recommendation/linux-serving-v1/.

The early diagnostic compared ranking indices relative to each fusion array. Since two fusion positions swap, those relative index arrays differ; that does **not** establish a different ranked item output. The completed [v2 result](../linux-serving-v2/result.json) compares actual ordered item IDs and aligned scores: all 200 learned per-item scores and final item ranking positions match on all 1,000 requests. Strict fusion-array order and explanation precision still fail. No tolerance or model was changed.

Read the [full Linux findings](../../../docs/linux-serving-findings.md) for the final interpretation, benchmarks and deployment block. No final-period data or AWS resources were used.
