# Evaluation summary

Runs: 5  
Samples: 50  
Sample errors: 0

## Conditions

| Evidence | Model | n | Errors | Overall | Strict | Format | Count | Time | Component | Reason | Mean final-attempt tokens | Final-attempt cost USD | Recorded gateway cost USD | Mean seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | openai/alibaba/qwen3.7-flash | 10 | 0 | 0.117 ± 0.079 | 0.000 ± 0.000 | 1.000 | 1.000 | 0.167 | 0.333 | 0.000 | 235654 | 0.0791 | 0.0173 (50/140 calls) | 216.52 |
| all | openai/deepseek/deepseek-v4-flash-0731 | 10 | 0 | 0.117 ± 0.079 | 0.000 ± 0.000 | 0.800 | 0.800 | 0.167 | 0.333 | 0.000 | 351894 | 0.2328 | 0.0557 (50/162 calls) | 353.15 |
| all | openai/meta/muse-spark-1.2 | 10 | 0 | 0.267 ± 0.117 | 0.100 ± 0.100 | 1.000 | 1.000 | 0.500 | 0.500 | 0.000 | 405393 | 2.1739 | 0.6243 (50/112 calls) | 510.70 |
| all | openai/minimax/minimax-m3 | 10 | 0 | 0.167 ± 0.086 | 0.000 ± 0.000 | 1.000 | 1.000 | 0.167 | 0.500 | 0.000 | 206766 | 0.2447 | 0.0815 (50/102 calls) | 261.41 |
| all | openai/openai/gpt-5.6-luna | 10 | 0 | 0.117 ± 0.079 | 0.000 ± 0.000 | 1.000 | 1.000 | 0.333 | 0.167 | 0.000 | 30813 | 0.0426 | 0.0484 (40/40 calls) | 126.37 |

> Overall and strict values show mean ± standard error when n > 1.
> Estimated cost uses the checked-in rate table. Recorded gateway cost
> sums only raw responses retained in the Inspect log; the call fraction
> makes incomplete coverage explicit.
> Final-attempt token/cost columns omit work discarded by whole-sample
> retries. The run-resource table includes those attempts.

## Reliability and behavior

| Evidence | Model | Limits | Sample retries | Retained HTTP retries | Model calls | Tool calls | Tool errors | First-submit pass | Rejected submissions | Providers in raw call records |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| all | openai/alibaba/qwen3.7-flash | 0 | 0 | 0 | 140 | 185 | 21 | 1/10 | 9 | alibaba (50) |
| all | openai/deepseek/deepseek-v4-flash-0731 | 2 | 4 | 1 | 162 | 247 | 12 | 2/8 | 6 | alibaba (50) |
| all | openai/meta/muse-spark-1.2 | 0 | 0 | 10 | 112 | 342 | 16 | 8/10 | 2 | meta (50) |
| all | openai/minimax/minimax-m3 | 0 | 0 | 2 | 102 | 232 | 18 | 1/10 | 9 | minimax (50) |
| all | openai/openai/gpt-5.6-luna | 0 | 0 | 6 | 40 | 114 | 2 | 9/10 | 1 | openai (40) |

> Event-level counts describe retained sample attempts. Inspect preserves the
> number of discarded sample retries and their resource usage, but not every
> intermediate tool/model event from those attempts.

## Run resources

| Evidence | Model | Runs | Total tokens | Estimated cost USD | Wall time |
|---|---|---:|---:|---:|---:|
| all | openai/alibaba/qwen3.7-flash | 1 | 2356541 | 0.0791 | 1088s |
| all | openai/deepseek/deepseek-v4-flash-0731 | 1 | 4906682 | 0.3249 | 3277s |
| all | openai/meta/muse-spark-1.2 | 1 | 4053927 | 2.1739 | 2723s |
| all | openai/minimax/minimax-m3 | 1 | 2067657 | 0.2447 | 1311s |
| all | openai/openai/gpt-5.6-luna | 1 | 308127 | 0.0426 | 656s |

## Task slices

| Evidence | Source | System | Task | n | Overall | Strict | Format | Count | Tokens | Mean cost USD | Seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | openrca | Bank | task_1 | 10 | 0.000 | 0.000 | 1.000 | 1.000 | 118937 | 0.0270 | 175.79 |
| all | openrca | Bank | task_2 | 5 | 0.000 | 0.000 | 1.000 | 1.000 | 212450 | 0.0631 | 265.07 |
| all | openrca | Bank | task_3 | 5 | 0.000 | 0.000 | 0.800 | 0.800 | 387044 | 0.0710 | 320.39 |
| all | openrca | Bank | task_4 | 5 | 0.200 | 0.000 | 0.800 | 0.800 | 437149 | 0.0554 | 372.50 |
| all | openrca | Bank | task_5 | 10 | 0.250 | 0.100 | 1.000 | 1.000 | 169814 | 0.0583 | 276.44 |
| all | openrca | Bank | task_6 | 10 | 0.100 | 0.000 | 1.000 | 1.000 | 350145 | 0.0739 | 407.04 |
| all | openrca | Bank | task_7 | 5 | 0.667 | 0.000 | 1.000 | 1.000 | 146605 | 0.0466 | 259.76 |

> Synthetic contract-fixture scores validate plumbing only; they are not model
> performance claims on OpenRCA.
> Single-epoch real-data pilots are descriptive and should not be treated as
> statistically stable model rankings.
