# Final release protocol, declared before access

The user authorized freezing the selected model/protocol and one local final test, with **$0 AWS spending**. Settings: [final-evaluation.json](../config/final-evaluation.json). This v5 release supersedes the historical v1 static-retrieval plan for this evaluation; it does not edit prior hashed controls or relax any development command's final-access guard.

## Frozen choices

Keep the exact v3 selected **15-leaf, 200-tree LambdaRank** artifact, its training-only scaler and all 23 features. Artifact SHA256 is `c0eced95f926898a0a250906ad47c03a4371cdde4f8d3aaa1e764261746e1bcc`. There is no refit on validation/stress and no feature removal after the ablation. Score only this learner and **fusion**, which is both the strongest validation-selected reference and original order of its same 200 candidates. The two named comparisons therefore coincide.

Final interval: **September 24 inclusive through October 1 exclusive, 2014, UTC**. Select 50,000 eligible complete sessions by ascending MD5 of session ID plus the fixed `:2718` salt, with session ID breaking ties; retain all their eligible prefixes. Use all if fewer exist. The cap/rule are fixed before materialization and do not depend on item identity or model success. This is a sampled final temporal evaluation, not a claim to score every final-period visit.

Use the existing duplicate/ambiguity/containment rules: exact-deduplicated audited events, strict chronological immediate pairs, exclude a pair touching a multi-event timestamp block, never bridge removed pairs, retain repeats, unfamiliar products and every retrieval miss. Labels are attached after candidate/feature construction and prediction.

Retrieval keeps the v2/v3 **daily historical refresh** rule. Each visit uses the model fitted from sessions starting on/after July 19 and ending strictly before its start-day midnight, fixed for that whole visit. Seven cutoffs cover September 24–30. **Earlier completed final-week visits may enter later retrieval snapshots**, as in sequential deployment; future visits and the evaluated visit never enter their own snapshot. Ranker weights and scaling remain unchanged and never fit final labels. Thus the final test evaluates a predeclared sequential refresh policy, rather than seven days of a single stale catalog.

## Evidence before opening the final period

Test eligibility, whole-session sampling, historical boundaries, tie handling, metric weighting and exclusive-run guards on synthetic fixtures. Reproduce the new query/sampling path on the original development-stress cohort; reproduce a September 23 retrieval artifact and replay 100 same-day selected-model queries against saved v3 ranks. No original final data is accessed for these checks.

Commit the tested code, then generate and commit a release freeze containing the code revision; all evaluation/eligibility/refresh/metric code hashes; configuration/protocol and preflight hashes; source archive/audit database identity; selected model/scaler/features; dependencies; and all prior report/control hashes. Audit database identity comes from the previously sealed v1 source manifest. A new final opener refuses uncommitted/changed freezes or sealed code. It claims an exclusive access ledger before reading/materializing final events.

After opening, build an isolated final database and causal daily snapshots under that frozen recipe. Seal and commit cohort/source/snapshot hashes **before** scoring the selected models. Dynamic snapshot hashes cannot exist before their permitted historical inputs are opened; the source identity, fitting algorithm, cutoffs and inclusion rule are frozen beforehand. Preserve the old development database and every prior artifact/report unchanged.

## One scoring run and verification

Claim a scoring ledger before the first final prediction. Store complete candidate IDs and selected-model scores in ignored local checkpoints, along with per-query ranks and diagnostic metadata. Refuse a second ordinary open/fit/score or replacement of finished results. A clearly marked technical resume may reuse only matching checkpoints under the identical committed freeze; no changed code/model/data/design or post-result selection is permitted. A completed result cannot be reopened by resume. Verification reads the same frozen outputs and performs fixed real-query reproduction, not a new model-selection experiment.

Independently verify candidate uniqueness, all target ranks from saved scores, metrics in SQL, paired intervals, snapshot history/support and selected-model score replay. Publish aggregate evidence, not browsing sequences, candidates, predictions or fitted artifacts.

## Metrics and decision rules

Primary: Hit@10 averaged within each visit, then across visits. Secondary: mean-session MRR@10, click Hit/MRR/NDCG, different-item/repeat/prefix/unseen/frequency slices, fixed-pool recall@200, first-100 output coverage and daily variation. Report unique recommended top-ten items relative to the union of historical snapshot catalogs plus observed prefix items in this cohort. Runtime is offline processing evidence; production serving latency is not measured here.

Use 2,000 paired whole-session bootstrap resamples, seed 2718, for Hit@10 difference, relative MRR change and different-item click Hit@10 difference. Models stay fixed during resampling; shared products, temporal dependence and training/selection uncertainty remain limitations.

The gain **holds directionally** if the full-period Hit@10 difference and its descriptive paired 95% lower bound are positive, relative mean-session MRR change is at least -1%, and different-item click Hit@10 change is at least -2 points. Report individual outcomes if only some criteria pass. The unchanged **strong-result target** additionally requires at least **two absolute Hit@10 points** against both references. Directional replication is not the same claim as meeting that target.

September 30 is partial because the source ends near 03:00 UTC. Primary results include it. Also report that prediction date separately and a complete-day sensitivity using the **same saved predictions**, restricted to sampled visits ending before September 30. Neither sensitivity can replace the predeclared primary result or determine model choice.

Report whether the gain is positive and how its magnitude compares with development's +1.63 points. A smaller, null or negative final gain is a valid outcome. Do not change models, refit, tune, add final ablations or advertise live CTR/revenue/calibrated probabilities after seeing it. AWS resources and spending remain unchanged at **$0**.
