# Product recall project guide

December 16, 2026. Total budget: $15. AWS remains part of the project.

## What we will build

We will test whether consumer complaints provide early warning that a vehicle system, such as brakes or steering, will receive a recall report in the following year. We will compare a normal prediction model with a model that also uses facts extracted by AI.

The final project will run a small workflow on AWS: S3 stores the files, Bedrock reads complaints, SageMaker trains a model, Step Functions runs the steps in order, and Lambda/API Gateway returns saved predictions. We will run it on demand and remove temporary resources after the demonstration. There is no planned monthly bill.

The forecast describes a vehicle group: make, model, model year and system. It does not determine whether an individual car is safe. We start with cars, SUVs and light pickups. Household products and Amazon reviews are outside this first version.

## 1. Save the work in GitHub

The private repository is [salviromain/product-recall-forecast](https://github.com/salviromain/product-recall-forecast). It will hold the code, documents, data summaries and history of changes. Large raw files and passwords stay out of GitHub. Basic private repositories are included in [GitHub Free](https://github.com/pricing). Uploading code will not automatically start a paid AWS job.

## 2. Finish checking the data

We have already downloaded a public NHTSA sample containing 292,002 distinct complaints from 2020–2024, plus a recall archive containing 15,490 campaigns across product types. A complaint may occupy several component rows; we must avoid duplicate counts.

Next, we download the older history needed for training, standardize vehicle names and check how complaint component names relate to recall names. We manually inspect about 200 matches and nonmatches. You receive a report explaining how much usable data remains and whether enough separate recall campaigns exist for a fair test.

NHTSA says old records can change in its [data documentation](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt). Today's copy filtered by an old date is therefore an approximate historical reconstruction. We will document that limitation and begin saving snapshots for stronger future testing.

## 3. Define the question the model must answer

For each month, create one example for each eligible vehicle/system group. Use only earlier complaints. Mark the answer yes if its first recorded recall report arrives in the next 365 days, or no after a complete year without one. Already-recalled groups leave this particular task; recent examples without full follow-up remain unanswered.

You receive a dated table and clear inclusion rules. We decide the vehicle scope from data support before judging model performance. If reliable component matching is impossible, simplify the outcome to a vehicle-level recall and explain the change before training.

## 4. Train a baseline locally

First use complaint counts, their growth, vehicle age and already supplied crash, fire and injury fields. A baseline is the simple result that the AI version must improve on. Also try a conventional method that counts useful words in complaints. We tune these models on the existing computer, with no additional cloud charge.

## 5. Check a cheap AI reader in Bedrock

We manually label 300–500 complaints using a short checklist: what failed, the driving situation, sudden loss of function and previous repairs. You can help with these labels; I prepare the form and instructions. These human answers let us measure how often the AI is correct or invents information.

We begin with 100–500 complaints in Bedrock, then grow only if quality, token usage and budget are acceptable. Nova Lite is the current low-cost reference. The [AWS price list](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonBedrock/current/us-east-1/index.json) gives rates that make 10,000 complaints about $0.96 per pass at our assumed text lengths. We will verify account access and measure real usage first. Cheap extraction must still be accurate enough.

The study sample must cover a coherent set of vehicles and years. We do not scatter a few AI readings across a much larger table and pretend every row has complete AI features. If the budget cannot cover enough cases, report the AI comparison as a limited pilot. Process each distinct narrative once and reuse successful outputs.

## 6. Test whether AI improves the forecast

Compare numbers only, numbers plus conventional text features, and numbers plus AI facts on the same eligible examples. Train on earlier years and keep later years untouched for the final test. Our proposed final forecast dates are in 2022–2023, with outcomes followed through 2024, subject to enough data.

Measure how many top alerts were followed by recalls, how many separate campaigns we found and how early we warned. One campaign affecting many models is not many independent successes. Repeat checks after removing recall references and using stricter availability dates. You receive a comparison chart and an honest conclusion; improved AI performance is not guaranteed.

## 7. Demonstrate the workflow on AWS

Upload a small, frozen working dataset to S3. Use SageMaker for one brief CPU training job with a time limit. Save the model and test results. The larger tuning effort stays local.

Create a Step Functions workflow to coordinate data checks, Bedrock work, training and saving scores. Run it manually a few times. A future schedule can be described in code, but it stays disabled to avoid ongoing spending. Extraction results are cached so rerunning a workflow does not reread every complaint.

You receive evidence of a real AWS run, including job identifiers, results and an architecture explanation. This is a small AWS demonstration, not a continuously operating production system.

## 8. Show a score through an API

API Gateway and Lambda will accept a supported make, model, year and system and return a saved score, forecast date and supporting complaint trends. We use a ranking unless testing supports interpreting the score as a probability. Unsupported groups return unavailable.

Saved predictions avoid a continuously running SageMaker endpoint. We test with a small number of requests and restricted access. No chatbot, vector database, GPU or custom domain is needed.

## 9. Save the results and remove temporary resources

Keep the source code, data fingerprints, evaluation tables, extraction instructions and demonstration evidence. Save research files locally and remove temporary S3 copies, the test API and other resources after the demo. Limit logs and verify the teardown. Someone can reproduce the AWS demo from the code later; it does not have to remain online to be a valid portfolio project.

## How the $15 is allocated

| Item | Planned allocation |
| --- | ---: |
| Bedrock extraction and controlled prompt revisions | $4.00 |
| Short SageMaker jobs | $3.00 |
| S3 storage and requests | $1.00 |
| Step Functions, API Gateway, Lambda and logs | $1.00 |
| Additional testing and retries | $1.00 |
| Reserve, ideally unused | $5.00 |
| Total | $15.00 |

Target $5–$10 actual spending. These amounts are allocations, not exact quotes or guaranteed provider limits. The detailed calculations and sources are in docs/cost-estimate.md. The verified Nova Lite rates and retrieval date are saved in reports/bedrock-pricing-reference.json. No promotional credits are assumed; existing subscriptions and personal time are separate.

Before a paid run, check its current price and expected usage against the money remaining. Measure small runs, cache results, cap tokens/retries/runtime and stop before submitting work that exceeds the allocation. Budget alerts are useful but not a guaranteed immediate cutoff; [AWS explains their update timing](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html). Check tax and other AWS account usage too. No paid resources have been deployed yet.

## Your part and my part

I prepare the code, data checks, labeling form, models, deployment files and explanations. You help settle ambiguous human labels, review the results and provide the AWS access and spending authorization needed before paid deployment. We keep the total additional project budget at $15 and make no recurring hosting commitment.

Next comes the matching and outcome report, then the local baseline. Those steps need no paid cloud jobs. We will estimate the remaining effort once the matching quality and number of usable recall campaigns are clear.
