# Archived recall-forecasting investigation

The active project is now the [retail next-click recommender](../../README.md). This directory preserves the prior NHTSA feasibility work, text-feature experiment, original planning documents, code, tests and aggregate evidence.

The recall text test did not meet its pre-set promising-candidate criteria. Preserving that result explains why the project direction changed. These archived plans are historical snapshots; their AWS architecture and next steps do not govern the recommendation project.

## Evidence

- [Original project README](ORIGINAL_README.md)
- [Recall-signal findings](docs/recall-signal-findings.md)
- [Next-campaign findings](docs/next-campaign-findings.md)
- [Fresh text holdout findings](docs/text-holdout-findings.md)
- [Original requirements](requirements-feasibility.txt)

Sources and report contents are retained.

## Reproduction

The original repository commits and branches retain the original paths. The recall text report was committed at ae41f7c; the YOOCHOOSE feasibility/pivot starting point was 271da88. For original reproduction, check out the relevant historical revision separately and supply the matching ignored raw archives and fitted artifacts. Moving this archive does not copy raw data into it or rewrite frozen model manifests.

Archived unit tests can be run from the active root with `python -m unittest discover -s archive/recall/tests -v` after installing archive/recall/requirements-feasibility.txt. They use synthetic fixtures and local config. Running archived data-processing scripts would require their original source/data layout; do not accidentally refresh sources and call that the original experiment.
