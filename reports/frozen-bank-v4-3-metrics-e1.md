# Evaluation summary

Runs: 5  
Samples: 50  
Sample errors: 0

## Conditions

| Evidence | Model | n | Errors | Overall | Strict | Format | Count | Time | Component | Reason | Mean final-attempt tokens | Final-attempt cost USD | Recorded gateway cost USD | Mean seconds |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| metrics | openai/alibaba/qwen3.7-flash | 10 | 0 | 0.267 ± 0.117 | 0.100 ± 0.100 | 1.000 | 1.000 | 0.333 | 0.333 | 0.200 | 65477 | 0.0240 | 0.0145 (48/64 calls) | 85.77 |
| metrics | openai/deepseek/deepseek-v4-flash-0731 | 10 | 0 | 0.300 ± 0.133 | 0.200 ± 0.133 | 0.900 | 0.900 | 0.333 | 0.333 | 0.400 | 207371 | 0.1613 | 0.0540 (45/93 calls) | 185.45 |
| metrics | openai/meta/muse-spark-1.2 | 10 | 0 | 0.300 ± 0.133 | 0.200 ± 0.133 | 1.000 | 1.000 | 0.333 | 0.333 | 0.400 | 327054 | 1.9417 | 0.5992 (50/103 calls) | 296.91 |
| metrics | openai/minimax/minimax-m3 | 10 | 0 | 0.183 ± 0.107 | 0.100 ± 0.100 | 0.900 | 0.900 | 0.167 | 0.167 | 0.200 | 199831 | 0.2128 | 0.0741 (49/100 calls) | 228.56 |
| metrics | openai/openai/gpt-5.6-luna | 10 | 0 | 0.317 ± 0.137 | 0.200 ± 0.133 | 1.000 | 1.000 | 0.333 | 0.333 | 0.400 | 23698 | 0.0344 | 0.0392 (35/35 calls) | 71.60 |

> Overall and strict values show mean ± standard error when n > 1.
> Estimated cost uses the checked-in rate table. Recorded gateway cost
> sums only raw responses retained in the Inspect log; the call fraction
> makes incomplete coverage explicit.
> Final-attempt token/cost columns omit work discarded by whole-sample
> retries. The run-resource table includes those attempts.

## Reliability and behavior

| Evidence | Model | Limits | Sample retries | Retained HTTP retries | Model calls | Tool calls | Tool errors | First-submit pass | Rejected submissions | Providers in raw call records |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| metrics | openai/alibaba/qwen3.7-flash | 0 | 0 | 0 | 64 | 79 | 9 | 1/10 | 9 | alibaba (48) |
| metrics | openai/deepseek/deepseek-v4-flash-0731 | 1 | 1 | 0 | 93 | 155 | 6 | 4/9 | 5 | alibaba (45) |
| metrics | openai/meta/muse-spark-1.2 | 0 | 0 | 7 | 103 | 227 | 3 | 7/10 | 3 | meta (50) |
| metrics | openai/minimax/minimax-m3 | 1 | 0 | 1 | 100 | 233 | 16 | 1/9 | 8 | minimax (49) |
| metrics | openai/openai/gpt-5.6-luna | 0 | 0 | 1 | 35 | 80 | 1 | 9/10 | 1 | openai (35) |

> Event-level counts describe retained sample attempts. Inspect preserves the
> number of discarded sample retries and their resource usage, but not every
> intermediate tool/model event from those attempts.

## Run resources

| Evidence | Model | Runs | Total tokens | Estimated cost USD | Wall time |
|---|---|---:|---:|---:|---:|
| metrics | openai/alibaba/qwen3.7-flash | 1 | 654774 | 0.0240 | 436s |
| metrics | openai/deepseek/deepseek-v4-flash-0731 | 1 | 2824818 | 0.2115 | 1784s |
| metrics | openai/meta/muse-spark-1.2 | 1 | 3270543 | 1.9417 | 1502s |
| metrics | openai/minimax/minimax-m3 | 1 | 1998312 | 0.2128 | 1145s |
| metrics | openai/openai/gpt-5.6-luna | 1 | 236975 | 0.0344 | 362s |

## Task slices

| Evidence | Source | System | Task | n | Overall | Strict | Format | Count | Tokens | Mean cost USD | Seconds |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| metrics | openrca | Bank | task_1 | 10 | 0.000 | 0.000 | 1.000 | 1.000 | 69592 | 0.0241 | 103.45 |
| metrics | openrca | Bank | task_2 | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 137681 | 0.0464 | 147.63 |
| metrics | openrca | Bank | task_3 | 5 | 0.000 | 0.000 | 0.800 | 0.800 | 346237 | 0.0659 | 248.16 |
| metrics | openrca | Bank | task_4 | 5 | 0.500 | 0.200 | 0.800 | 0.800 | 180968 | 0.0516 | 335.96 |
| metrics | openrca | Bank | task_5 | 10 | 0.100 | 0.000 | 1.000 | 1.000 | 110823 | 0.0398 | 123.87 |
| metrics | openrca | Bank | task_6 | 10 | 0.150 | 0.000 | 1.000 | 1.000 | 236164 | 0.0647 | 192.24 |
| metrics | openrca | Bank | task_7 | 5 | 0.733 | 0.400 | 1.000 | 1.000 | 148819 | 0.0538 | 165.70 |

> Synthetic contract-fixture scores validate plumbing only; they are not model
> performance claims on OpenRCA.
> Single-epoch real-data pilots are descriptive and should not be treated as
> statistically stable model rankings.
