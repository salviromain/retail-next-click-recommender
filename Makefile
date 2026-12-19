PYTHON ?= .venv/bin/python

.PHONY: aws-plan aws-prepare aws-test-zip aws-check

aws-plan:
	$(PYTHON) scripts/aws_demo.py plan

aws-prepare:
	$(PYTHON) scripts/prepare_aws_demo.py

aws-test-zip:
	$(PYTHON) scripts/test_aws_demo_zip.py

aws-check:
	$(PYTHON) scripts/check_aws_preparation.py

.PHONY: package-model verify-serving benchmark-serving check-serving

package-model:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/package_local_model.py build

verify-serving:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/package_local_model.py verify

benchmark-serving:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/benchmark_local_serving.py

check-serving:
	$(PYTHON) scripts/check_serving_evidence.py

.PHONY: linux-replay linux-build linux-test check-linux linux-acceptance portable-package check-portable check-linux-legacy linux-acceptance-legacy

portable-package:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1 $(PYTHON) scripts/build_portable_serving.py

linux-replay: portable-package

linux-build:
	$(PYTHON) scripts/run_linux_serving.py build

linux-test:
	$(PYTHON) scripts/test_portable_linux.py

check-linux:
	$(PYTHON) scripts/check_portable_evidence.py

check-linux-legacy:
	$(PYTHON) scripts/check_linux_evidence.py

linux-acceptance:
	$(PYTHON) scripts/check_portable_evidence.py

check-portable:
	$(PYTHON) scripts/check_portable_evidence.py

linux-acceptance-legacy:
	$(PYTHON) scripts/check_linux_evidence.py --require-pass

.PHONY: check test verify-audit report download temporal-dataset baseline-fit baseline-evaluate training-export verify-baselines baseline-report refresh-fit refresh-evaluate verify-refresh refresh-report rerank-snapshots rerank-features verify-rerank-features rerank-fit rerank-validate rerank-stress verify-rerank rerank-report ablation-prepare ablation-fit ablation-evaluate verify-ablation ablation-report final-preflight final-freeze final-open final-fit final-score verify-final final-report

check:
	$(PYTHON) scripts/check_project.py

test:
	$(PYTHON) -m unittest discover -s tests -v

verify-audit:
	$(PYTHON) scripts/verify_yoochoose_results.py

report:
	$(PYTHON) scripts/report_yoochoose.py

download:
	$(PYTHON) scripts/download_yoochoose.py

temporal-dataset:
	$(PYTHON) scripts/build_temporal_dataset.py

baseline-fit:
	$(PYTHON) scripts/run_local_baselines.py fit

baseline-evaluate:
	$(PYTHON) scripts/run_local_baselines.py evaluate

training-export:
	$(PYTHON) scripts/run_local_baselines.py export

verify-baselines:
	$(PYTHON) scripts/verify_temporal_baselines.py

baseline-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_local_baselines.py

refresh-fit:
	$(PYTHON) scripts/run_retrieval_refresh.py fit

refresh-evaluate:
	$(PYTHON) scripts/run_retrieval_refresh.py evaluate

verify-refresh:
	$(PYTHON) scripts/verify_retrieval_refresh.py

refresh-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_retrieval_refresh.py

rerank-snapshots:
	$(PYTHON) scripts/run_learned_reranking.py snapshots

rerank-features:
	$(PYTHON) scripts/run_learned_reranking.py features --split $(SPLIT)

verify-rerank-features:
	$(PYTHON) scripts/verify_learned_reranking.py features --split $(SPLIT)

rerank-fit:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_learned_reranking.py fit

rerank-validate:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_learned_reranking.py validate

rerank-stress:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_learned_reranking.py stress

verify-rerank:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/verify_learned_reranking.py results

rerank-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_learned_reranking.py

ablation-prepare:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_feature_ablation.py prepare

ablation-fit:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_feature_ablation.py fit

ablation-evaluate:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_feature_ablation.py evaluate --split $(SPLIT)

verify-ablation:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/verify_feature_ablation.py

ablation-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_feature_ablation.py

final-preflight:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_final_evaluation.py preflight

final-freeze:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_final_evaluation.py freeze

final-open:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_final_evaluation.py open

final-fit:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_final_evaluation.py fit

final-score:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/run_final_evaluation.py score

verify-final:
	OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 $(PYTHON) scripts/verify_final_evaluation.py

final-report:
	MPLCONFIGDIR=.mplconfig $(PYTHON) scripts/report_final_evaluation.py
