# Evaluation summary

Runs: 5  
Samples: 50  
Sample errors: 0

## Conditions

| Evidence | Model | n | Errors | Overall | Strict | Format | Count | Time | Component | Reason | Mean final-attempt tokens | Final-attempt cost USD | Recorded gateway cost USD | Mean seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| metrics-traces | openai/alibaba/qwen3.7-flash | 10 | 0 | 0.267 ± 0.117 | 0.100 ± 0.100 | 1.000 | 1.000 | 0.333 | 0.333 | 0.200 | 114184 | 0.0402 | 0.0158 (50/91 calls) | 176.95 |
| metrics-traces | openai/deepseek/deepseek-v4-flash-0731 | 10 | 0 | 0.317 ± 0.137 | 0.200 ± 0.133 | 0.900 | 0.900 | 0.333 | 0.333 | 0.400 | 243660 | 0.2007 | 0.0539 (50/120 calls) | 430.97 |
| metrics-traces | openai/meta/muse-spark-1.2 | 10 | 0 | 0.383 ± 0.145 | 0.300 ± 0.153 | 1.000 | 1.000 | 0.500 | 0.333 | 0.400 | 363299 | 2.0056 | 0.6759 (50/106 calls) | 441.31 |
| metrics-traces | openai/minimax/minimax-m3 | 10 | 0 | 0.333 ± 0.129 | 0.200 ± 0.133 | 1.000 | 1.000 | 0.333 | 0.333 | 0.400 | 150465 | 0.1993 | 0.0761 (50/96 calls) | 321.22 |
| metrics-traces | openai/openai/gpt-5.6-luna | 10 | 0 | 0.233 ± 0.109 | 0.100 ± 0.100 | 1.000 | 1.000 | 0.333 | 0.167 | 0.200 | 30634 | 0.0417 | 0.0478 (40/41 calls) | 161.16 |

> Overall and strict values show mean ± standard error when n > 1.
> Estimated cost uses the checked-in rate table. Recorded gateway cost
> sums only raw responses retained in the Inspect log; the call fraction
> makes incomplete coverage explicit.
> Final-attempt token/cost columns omit work discarded by whole-sample
> retries. The run-resource table includes those attempts.

## Reliability and behavior

| Evidence | Model | Limits | Sample retries | Retained HTTP retries | Model calls | Tool calls | Tool errors | First-submit pass | Rejected submissions | Providers in raw call records |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| metrics-traces | openai/alibaba/qwen3.7-flash | 0 | 0 | 0 | 91 | 114 | 13 | 1/10 | 10 | alibaba (50) |
| metrics-traces | openai/deepseek/deepseek-v4-flash-0731 | 1 | 1 | 3 | 120 | 205 | 11 | 5/9 | 4 | alibaba (50) |
| metrics-traces | openai/meta/muse-spark-1.2 | 0 | 0 | 11 | 106 | 280 | 13 | 6/10 | 4 | meta (50) |
| metrics-traces | openai/minimax/minimax-m3 | 0 | 0 | 1 | 96 | 212 | 13 | 3/10 | 7 | minimax (50) |
| metrics-traces | openai/openai/gpt-5.6-luna | 0 | 0 | 3 | 41 | 96 | 1 | 9/10 | 1 | openai (40) |

> Event-level counts describe retained sample attempts. Inspect preserves the
> number of discarded sample retries and their resource usage, but not every
> intermediate tool/model event from those attempts.

## Run resources

| Evidence | Model | Runs | Total tokens | Estimated cost USD | Wall time |
|---|---|---:|---:|---:|---:|
| metrics-traces | openai/alibaba/qwen3.7-flash | 1 | 1141845 | 0.0402 | 986s |
| metrics-traces | openai/deepseek/deepseek-v4-flash-0731 | 1 | 2627848 | 0.2150 | 2595s |
| metrics-traces | openai/meta/muse-spark-1.2 | 1 | 3632992 | 2.0056 | 2219s |
| metrics-traces | openai/minimax/minimax-m3 | 1 | 1504651 | 0.1993 | 1617s |
| metrics-traces | openai/openai/gpt-5.6-luna | 1 | 306341 | 0.0417 | 851s |

## Task slices

| Evidence | Source | System | Task | n | Overall | Strict | Format | Count | Tokens | Mean cost USD | Seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| metrics-traces | openrca | Bank | task_1 | 10 | 0.000 | 0.000 | 1.000 | 1.000 | 126517 | 0.0416 | 271.25 |
| metrics-traces | openrca | Bank | task_2 | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 128877 | 0.0393 | 234.25 |
| metrics-traces | openrca | Bank | task_3 | 5 | 0.000 | 0.000 | 1.000 | 1.000 | 189108 | 0.0552 | 397.41 |
| metrics-traces | openrca | Bank | task_4 | 5 | 0.600 | 0.200 | 1.000 | 1.000 | 188352 | 0.0460 | 251.85 |
| metrics-traces | openrca | Bank | task_5 | 10 | 0.250 | 0.100 | 1.000 | 1.000 | 124738 | 0.0340 | 236.25 |
| metrics-traces | openrca | Bank | task_6 | 10 | 0.250 | 0.200 | 0.900 | 0.900 | 275782 | 0.0696 | 382.95 |
| metrics-traces | openrca | Bank | task_7 | 5 | 0.467 | 0.000 | 1.000 | 1.000 | 244075 | 0.0666 | 398.80 |

> Synthetic contract-fixture scores validate plumbing only; they are not model
> performance claims on OpenRCA.
> Single-epoch real-data pilots are descriptive and should not be treated as
> statistically stable model rankings.
