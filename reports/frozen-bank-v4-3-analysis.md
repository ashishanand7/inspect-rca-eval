# Frozen Bank study analysis

- Runs: 25
- Retained final samples: 250
- Models: 5
- Cases: 10

## Evidence conditions by epoch

| Evidence | Epoch | n | Overall | Strict | Format | Tokens/sample | Seconds/sample |
|---|---:|---:|---:|---:|---:|---:|---:|
| all | 1 | 50 | 0.157 ± 0.077 | 0.020 ± 0.020 | 0.960 ± 0.027 | 246104 | 293.6 |
| all | 2 | 50 | 0.193 ± 0.081 | 0.080 ± 0.044 | 0.920 ± 0.044 | 250621 | 269.9 |
| all | 3 | 50 | 0.183 ± 0.067 | 0.060 ± 0.031 | 0.940 ± 0.031 | 255692 | 263.2 |
| metrics | 1 | 50 | 0.273 ± 0.112 | 0.160 ± 0.102 | 0.960 ± 0.027 | 164686 | 173.7 |
| metrics-traces | 1 | 50 | 0.307 ± 0.112 | 0.180 ± 0.101 | 0.980 ± 0.020 | 180449 | 306.3 |

> Uncertainty is standard error over case-level means, keeping repeated
> runs of the same case from masquerading as independent benchmark items.

## Paired evidence effects

| Evidence | Reference | Pairs | Mean Δ overall | Case-cluster SE | W/T/L cases |
|---|---|---:|---:|---:|---:|
| metrics | all | 50 | +0.117 | 0.108 | 4/5/1 |
| metrics-traces | all | 50 | +0.150 | 0.109 | 3/6/1 |
| metrics-traces | metrics | 50 | +0.033 | 0.054 | 3/5/2 |

### Requested-field diagnostics

| Contrast | Field | Pairs | Mean Δ | Case-cluster SE |
|---|---|---:|---:|---:|
| metrics - all | time | 30 | +0.033 | 0.080 |
| metrics - all | component | 30 | -0.067 | 0.084 |
| metrics - all | reason | 25 | +0.320 | 0.185 |
| metrics-traces - all | time | 30 | +0.100 | 0.100 |
| metrics-traces - all | component | 30 | -0.067 | 0.112 |
| metrics-traces - all | reason | 25 | +0.320 | 0.185 |
| metrics-traces - metrics | time | 30 | +0.067 | 0.042 |
| metrics-traces - metrics | component | 30 | +0.000 | 0.115 |
| metrics-traces - metrics | reason | 25 | +0.000 | 0.126 |

> Field rows include only cases that request that field; their denominators
> therefore differ from the 50-pair overall comparison.

Non-zero case contributions for `metrics - all`: #0015 +0.300, #0017 +0.100, #0020 -0.300, #0023 +0.067, #0057 +1.000.

Non-zero case contributions for `metrics-traces - all`: #0015 +0.400, #0018 +0.300, #0023 -0.200, #0057 +1.000.

Non-zero case contributions for `metrics-traces - metrics`: #0015 +0.100, #0017 -0.100, #0018 +0.300, #0020 +0.300, #0023 -0.267.

## Telemetry-free prior calibration

Prior overall: 0.333. All-evidence paired delta: -0.156 ± 0.117 SE across cases (2/3/5 W/T/L).

> This baseline reads other benchmark labels and no telemetry. It is a
> transductive calibration floor, not an RCA system.

## All-evidence repeat stability

| Model | Overall | Epoch SD | Same answer | Pairwise agreement | Stable strict |
|---|---:|---:|---:|---:|---:|
| DeepSeek | 0.244 ± 0.097 | 0.111 | 4/10 | 66.7% | 8/10 |
| Luna | 0.106 ± 0.070 | 0.019 | 9/10 | 93.3% | 10/10 |
| MiniMax | 0.122 ± 0.065 | 0.107 | 2/10 | 47.6% | 9/10 |
| Muse | 0.283 ± 0.122 | 0.029 | 8/10 | 83.3% | 9/10 |
| Qwen | 0.133 ± 0.078 | 0.029 | 7/10 | 76.7% | 10/10 |

> Aggregate or strict-score stability does not imply diagnosis stability.
> Semantic agreement compares canonical parsed answers across epochs.

## Full-run resources by evidence epoch

| Evidence | Epoch | Runs | Total tokens | Estimated cost USD | Cumulative model-run time |
|---|---:|---:|---:|---:|---:|
| all | 1 | 5 | 13692934 | 2.8653 | 9055s |
| all | 2 | 5 | 12531029 | 2.5611 | 7147s |
| all | 3 | 5 | 12873224 | 2.8617 | 12662s |
| metrics | 1 | 5 | 8985422 | 2.4244 | 5229s |
| metrics-traces | 1 | 5 | 9213677 | 2.5019 | 8268s |

> Full-run totals include work discarded by whole-sample retries. Wall
> time is summed across model runs and is not end-to-end study latency.

## Reliability and full-run resources

| Evidence | Model | Runs | n | Limits | Sample retries | Tool errors | First-submit pass | Total tokens | Estimated cost USD | Wall time |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all | Qwen | 3 | 30 | 0 | 0 | 62 | 3/30 | 6467117 | 0.2177 | 2973s |
| all | DeepSeek | 3 | 30 | 4 | 4 | 38 | 5/26 | 11191246 | 0.8893 | 6976s |
| all | Muse | 3 | 30 | 0 | 0 | 54 | 22/30 | 11503590 | 6.1071 | 6647s |
| all | MiniMax | 3 | 30 | 5 | 2 | 45 | 4/25 | 8983465 | 0.9501 | 10415s |
| all | Luna | 3 | 30 | 0 | 0 | 4 | 27/30 | 951769 | 0.1238 | 1853s |
| metrics | Qwen | 1 | 10 | 0 | 0 | 9 | 1/10 | 654774 | 0.0240 | 436s |
| metrics | DeepSeek | 1 | 10 | 1 | 1 | 6 | 4/9 | 2824818 | 0.2115 | 1784s |
| metrics | Muse | 1 | 10 | 0 | 0 | 3 | 7/10 | 3270543 | 1.9417 | 1502s |
| metrics | MiniMax | 1 | 10 | 1 | 0 | 16 | 1/9 | 1998312 | 0.2128 | 1145s |
| metrics | Luna | 1 | 10 | 0 | 0 | 1 | 9/10 | 236975 | 0.0344 | 362s |
| metrics-traces | Qwen | 1 | 10 | 0 | 0 | 13 | 1/10 | 1141845 | 0.0402 | 986s |
| metrics-traces | DeepSeek | 1 | 10 | 1 | 1 | 11 | 5/9 | 2627848 | 0.2150 | 2595s |
| metrics-traces | Muse | 1 | 10 | 0 | 0 | 13 | 6/10 | 3632992 | 2.0056 | 2219s |
| metrics-traces | MiniMax | 1 | 10 | 0 | 0 | 13 | 3/10 | 1504651 | 0.1993 | 1617s |
| metrics-traces | Luna | 1 | 10 | 0 | 0 | 1 | 9/10 | 306341 | 0.0417 | 851s |

## Cross-model shared wrong answers

| Evidence | Epoch | Case | Models | Consensus | Target |
|---|---:|---|---:|---|---|
| all | 1 | Bank:0021 | 5 | `{"1":{"root cause component":"Tomcat04","root cause occurrence datetime":"2021-03-09 16:51:00"}}` | `{"1":{"root cause component":"MG02","root cause occurrence datetime":"2021-03-09 16:56:00"}}` |
| all | 1 | Bank:0022 | 5 | `{"1":{"root cause occurrence datetime":"2021-03-09 19:16:00"}}` | `{"1":{"root cause occurrence datetime":"2021-03-09 19:14:00"}}` |
| all | 1 | Bank:0023 | 5 | `{"1":{"root cause component":"apache01","root cause occurrence datetime":"2021-03-09 20:26:00","root cause reason":"network latency"}}` | `{"1":{"root cause component":"apache01","root cause occurrence datetime":"2021-03-09 20:25:00","root cause reason":"network packet loss"}}` |
| all | 2 | Bank:0021 | 5 | `{"1":{"root cause component":"Tomcat04","root cause occurrence datetime":"2021-03-09 16:51:00"}}` | `{"1":{"root cause component":"MG02","root cause occurrence datetime":"2021-03-09 16:56:00"}}` |
| all | 2 | Bank:0022 | 5 | `{"1":{"root cause occurrence datetime":"2021-03-09 19:16:00"}}` | `{"1":{"root cause occurrence datetime":"2021-03-09 19:14:00"}}` |
| all | 3 | Bank:0021 | 5 | `{"1":{"root cause component":"Tomcat04","root cause occurrence datetime":"2021-03-09 16:51:00"}}` | `{"1":{"root cause component":"MG02","root cause occurrence datetime":"2021-03-09 16:56:00"}}` |
| all | 3 | Bank:0022 | 5 | `{"1":{"root cause occurrence datetime":"2021-03-09 19:16:00"}}` | `{"1":{"root cause occurrence datetime":"2021-03-09 19:14:00"}}` |
| metrics | 1 | Bank:0021 | 5 | `{"1":{"root cause component":"Tomcat04","root cause occurrence datetime":"2021-03-09 16:51:00"}}` | `{"1":{"root cause component":"MG02","root cause occurrence datetime":"2021-03-09 16:56:00"}}` |
| metrics | 1 | Bank:0022 | 5 | `{"1":{"root cause occurrence datetime":"2021-03-09 19:16:00"}}` | `{"1":{"root cause occurrence datetime":"2021-03-09 19:14:00"}}` |
| metrics-traces | 1 | Bank:0019 | 5 | `{"1":{"root cause component":"MG01"}}` | `{"1":{"root cause component":"MG02"}}` |
| metrics-traces | 1 | Bank:0021 | 5 | `{"1":{"root cause component":"Tomcat04","root cause occurrence datetime":"2021-03-09 16:51:00"}}` | `{"1":{"root cause component":"MG02","root cause occurrence datetime":"2021-03-09 16:56:00"}}` |
| metrics-traces | 1 | Bank:0022 | 5 | `{"1":{"root cause occurrence datetime":"2021-03-09 19:16:00"}}` | `{"1":{"root cause occurrence datetime":"2021-03-09 19:14:00"}}` |

## Reproducibility boundary

- Dataset SHA-256: `25e1c09cb948b8e54f8e2f880e7f961bdfab11866864cf4223368d752a9b55c6`
- Selection SHA-256: `ced4a9409f2a1c55e41f9c84a1e27c767d130904a7e7c1a79e9f806fc47d7439`
- Implementation revision: `e7cdd8db3d1dfaff1645d373ca07c22f146faa18`
- Lockfile SHA-256: `410446fa46bc91f7ac4181284f434439c5ebbec72eed0009c761417a9e927a5b`
- Analysis module SHA-256: `10f1f91213c43388f36fb9267f93160007593bb8ad4dd6faced0d581aef9fb49`

> Estimated costs use the checked-in rate table and may not reproduce
> gateway tiering exactly. Token counts are the stronger resource measure.
> Synthetic fixtures are excluded from this study; they validate contracts only.
