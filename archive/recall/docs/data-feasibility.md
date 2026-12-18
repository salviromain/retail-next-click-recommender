# Data feasibility, checked December 16, 2026

**December 17 update:** the [local prediction screen](recall-signal-findings.md) finds advance complaint information but weak/uncertain incremental value for first-component recalls. A separate [exploratory next-campaign follow-up](next-campaign-findings.md) has more promising point estimates, still with substantial uncertainty and limited campaign coverage. Continue local text/target validation before AWS construction. The access/schema findings below remain the original download audit.

**Recommendation: proceed with an NHTSA vehicle pilot.** The data is accessible and contains the essential inputs. Complete the label audit before paying for extraction or building AWS infrastructure. CPSC is a possible second project, with a separate matching problem.

## What was actually verified

Downloaded the following directly from NHTSA without an API key, checked ZIP checksums, and parsed every data row in these two archives:

| Source | Observed result |
| --- | --- |
| [2020–2024 complaints](https://static.nhtsa.gov/odi/ffdd/cmpl/COMPLAINTS_RECEIVED_2020-2024.zip) | 418,890 component rows; 292,002 distinct ODI complaint numbers; 51 fields per row |
| [Post-2010 recall archive](https://static.nhtsa.gov/odi/ffdd/rcl/FLAT_RCL_POST_2010.zip) | 249,454 rows; 15,490 distinct campaign numbers across all product types; 29 fields per row |

These are counts from this downloaded snapshot, not estimates of the entire complaint database or counts of unique vehicles. The [audit report](../reports/nhtsa_pilot_audit.json) contains the exact hashes and results; [the script](../scripts/verify_nhtsa.py) reproduces them. The [official download catalog](https://www.nhtsa.gov/nhtsa-datasets-and-apis) also lists older complaint partitions and pre-2010 recalls needed for the full study.

Observed quality checks:

- Zero malformed rows, blank narratives or unparseable complaint received/added dates in the pilot. All recall report dates parsed.
- One complaint-component row contained an invalid UTF-8 sequence, replaced during this diagnostic. Quarantine and inspect that record before modeling.
- 5,931 complaint rows failed the audit's basic make/model/year eligibility check. This check does not identify passenger vehicles; vehicle-type filtering is still required.
- The recall archive includes 222,614 rows marked as vehicle recalls; these also include vehicles outside the planned passenger-vehicle scope.
- Eight complaint rows had a file-added date after the received date. Neither field is a proven public-release timestamp.

## Fields that support the project

The [complaint dictionary](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt) documents narratives (`CDESCR`), make/model/year, component descriptions, received dates (`LDATE`), file-added dates (`DATEA`) and incident dates (`FAILDATE`). It already supplies crash, fire, injury and death fields. These belong in the structured baseline. ODI numbers repeat across component rows, so deduplicate narrative extraction by complaint and count unique complaint–component assignments.

The [recall dictionary](https://static.nhtsa.gov/odi/ffdd/rcl/RCL.txt) supplies campaigns (`CAMPNO`), make/model/year, components, product type and report-received date (`RCDATE`). Owner notification and record creation are separate dates. One campaign expands into multiple vehicle/component rows; row counts are not campaign counts.

## Do the datasets link?

An initial uppercase exact match found:

| Diagnostic | Count |
| --- | ---: |
| Distinct eligible complaint make/model/year keys | 10,697 |
| Those with any vehicle recall in the downloaded archive | 7,635 |
| Distinct complaint make/model/year/component-root keys | 67,954 |
| Those matching any vehicle recall/component-root key | 10,782 |

For this diagnostic only, a component root is the text before the first colon. This is not an approved crosswalk. Complaint roots include `ENGINE`, `SERVICE BRAKES` and `VISIBILITY/WIPER`, while recall roots include `ENGINE AND ENGINE COOLING`, `SERVICE BRAKES, HYDRAULIC` and `VISIBILITY`. Exact matching misses related systems, while indiscriminate merging can link unrelated failures.

There were 27,791 distinct campaign–vehicle–component-root events reported in 2021–2024, of which 2,202 had an exactly matched complaint with an availability proxy 90–365 days earlier. This is evidence that candidate histories exist. It is **not** positive-label prevalence, validated linkage, evidence of causation or predictive performance. It includes all vehicle types, repeated campaigns and current revisions.

## The main limitation: historical availability

NHTSA explicitly documents revised historical records and changes to names and components in its [complaint file documentation](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt). Thus today's download filtered by an old received date is an approximate retrospective reconstruction. The dictionary also records fields appended in April 2026, so a parser assuming an older fixed layout would be wrong today.

Use the later of received and file-added dates as a conservative *proxy*, exclude invalid dates, and run 30/90-day lag sensitivity checks. Start storing immutable snapshots now. These measures cannot recover prior narrative versions or prove the original publication date. Describe historical results accordingly; a prospective evaluation using newly captured snapshots is the stronger follow-up.

Also, 104,048 complaint-component rows contain the word prefix `recall` in their narratives, approximately 24.8% of rows. These are not automatically invalid, but existing recall discussion is a substantial leakage risk. Count at complaint level during the next audit and compare results with such complaints excluded or masked.

## CPSC: documented availability, separate validation needed

[CPSC's recall API](https://www.cpsc.gov/Recalls/CPSC-Recalls-Application-Program-Interface-API-Information) documents machine-readable XML/JSON recalls. [SaferProducts.gov](https://www.saferproducts.gov/PublicSearch) links a public database export of recalls and unsafe product reports. Its [developer FAQ](https://www.saferproducts.gov/FAQs/FrequentlyAskedQuestions11) documents incident narratives and publication dates; its incident API requires an application key.

I verified those official documentation pages and the export link, but did not download or parse the CPSC export, test authenticated incident access, or establish complaint-to-recall match quality. Brand/model descriptions and optional UPCs require their own audit. Do not assume CPSC records share NHTSA's identifiers or can be pooled into one model.

The retail-review alternative is not validated by this work. Reviews can support rating-change studies if suitable histories exist; actual product return rates require a dataset with return outcomes. Reviews alone do not establish that target.

## Decision

Data access and basic parsing: **pass for the downloaded NHTSA pilot**. Reliable component matching, forecast-label prevalence, sufficient independent recall campaigns and strict historical availability: **not yet established**. The next deliverable should be a reviewed label/cohort audit, followed by a local baseline.
